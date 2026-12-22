"""
    Application pour l'optimisation des tournées de livraison.
    Cette application utilise les services IGN pour calculer les itinéraires routiers 
    et vérifier les contraintes de gabarit.
    Elle permet de définir un dépôt, plusieurs points de livraison, et les caractéristiques du véhicule.
    L'utilisateur peut optimiser l'ordre des livraisons et obtenir une feuille de route détaillée.
    Les fonctionnalités incluent :
    - Géocodage d'adresses pour ajouter des points de livraison.
    - Calcul de la matrice des coûts entre le dépôt et les points de livraison.
    - Optimisation de l'ordre des livraisons pour minimiser le temps total de tournée.
    - Visualisation de la tournée sur une carte interactive avec les restrictions signalées.
    - Téléchargement de la feuille de route au format CSV et GPX.
    Les restrictions de gabarit sont vérifiées sur chaque tronçon de l'itinéraire, et les tronçons 
    problématiques sont mis en évidence sur la carte.
    Note : Cette application est un prototype et ne remplace pas la vérification réglementaire 
    ni la signalisation sur place.
    Elle est limitée à une seule tournée à la fois et ne gère pas encore la sectorisation Gillet–Miller 
    ni le traitement de grandes quantités de tournées.  
"""

from __future__ import annotations

import csv
import hashlib
import html
import io
import json
import uuid
from datetime import time
from math import inf
from typing import Any

import folium
import streamlit as st
from streamlit_folium import st_folium

from ign_services import IgnServiceError, NoRouteError, geocode_suggestions, get_road_leg
from planner import (
    VEHICLE_PRESETS,
    build_cost_matrix,
    choose_leg_route,
    constraint_groups,
    optimize_tour,
)
from tour import build_schedule, path_cost, route_path
from vehicle_diagram import truck_profile_svg


st.set_page_config(
    page_title="Tournées poids lourds",
    page_icon=":material/local_shipping:",
    layout="wide",
)

DEMO_DEPOT = {
    "name": "Dépôt — Lyon (exemple)",
    "lon": 4.8357,
    "lat": 45.7640,
}
DEMO_STOPS = [
    {"name": "Caluire-et-Cuire", "lon": 4.8477, "lat": 45.7983},
    {"name": "Villeurbanne", "lon": 4.8902, "lat": 45.7707},
    {"name": "Bron", "lon": 4.9086, "lat": 45.7333},
    {"name": "Saint-Priest", "lon": 4.9430, "lat": 45.6960},
    {"name": "Vénissieux", "lon": 4.8860, "lat": 45.6976},
    {"name": "Oullins", "lon": 4.8070, "lat": 45.7143},
]

VEHICLE_LABELS = {
    "height": ("Hauteur", "m", 1.0, 6.0, 0.05),
    "width": ("Largeur", "m", 1.0, 4.0, 0.05),
    "length": ("Longueur", "m", 2.0, 30.0, 0.1),
    "gross_weight": ("Poids total", "t", 1.0, 100.0, 0.5),
    "axle_weight": ("Poids par essieu", "t", 1.0, 30.0, 0.5),
}


def _new_stop(name: str, lon: float, lat: float, service_minutes: int = 10) -> dict[str, Any]:
    return {
        "id": uuid.uuid4().hex,
        "name": name,
        "lon": float(lon),
        "lat": float(lat),
        "service_minutes": int(service_minutes),
    }


def _init_state() -> None:
    if "depot" not in st.session_state:
        st.session_state.depot = dict(DEMO_DEPOT)
    if "stops" not in st.session_state:
        st.session_state.stops = [
            _new_stop(stop["name"], stop["lon"], stop["lat"])
            for stop in DEMO_STOPS
        ]
    if "return_to_depot" not in st.session_state:
        st.session_state.return_to_depot = True
    if "adr" not in st.session_state:
        st.session_state.adr = False
    if "route_result" not in st.session_state:
        st.session_state.route_result = None
    if "model_choice" not in st.session_state:
        st.session_state.model_choice = "Porteur 19 t"
    for field, value in VEHICLE_PRESETS["Porteur 19 t"].items():
        st.session_state.setdefault(f"vehicle_{field}", value)
    st.session_state.setdefault("default_service", 10)
    st.session_state.setdefault("departure_time", time(7, 0))
    st.session_state.setdefault("map_target", "Livraison")
    st.session_state.setdefault("map_style", "Plan IGN")
    st.session_state.setdefault("address_target", "Livraison")
    st.session_state.setdefault("address_query", "")
    st.session_state.setdefault("bulk_addresses", "")


def _mark_custom() -> None:
    st.session_state.model_choice = "Personnalisé"


def _apply_vehicle_preset() -> None:
    if st.session_state.model_choice == "Personnalisé":
        return
    preset = VEHICLE_PRESETS[st.session_state.model_choice]
    for field, value in preset.items():
        st.session_state[f"vehicle_{field}"] = value


def _invalidate_result() -> None:
    st.session_state.route_result = None


def _update_service_time(stop_id: str) -> None:
    value = st.session_state[f"service_{stop_id}"]
    for stop in st.session_state.stops:
        if stop["id"] == stop_id:
            stop["service_minutes"] = value
            break
    _invalidate_result()


def _input_signature(
    depot: dict[str, Any],
    stops: list[dict[str, Any]],
    vehicle: dict[str, float],
    adr: bool,
    return_to_depot: bool,
    departure: time,
) -> str:
    payload = {
        "depot": depot,
        "stops": stops,
        "vehicle": vehicle,
        "adr": adr,
        "return_to_depot": return_to_depot,
        "departure": departure.isoformat(),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def _add_address(name: str, lon: float, lat: float, target: str) -> None:
    if target == "Dépôt":
        st.session_state.depot = {"name": name, "lon": float(lon), "lat": float(lat)}
    else:
        st.session_state.stops.append(
            _new_stop(name, float(lon), float(lat), st.session_state.default_service)
        )
    _invalidate_result()


def _route_map(
    depot: dict[str, Any],
    stops: list[dict[str, Any]],
    result: dict[str, Any] | None,
    map_style: str,
) -> dict[str, Any]:
    vehicle_center = [depot["lat"], depot["lon"]]
    route_map = folium.Map(
        location=vehicle_center,
        zoom_start=11,
        tiles=None,
        control_scale=True,
    )
    if map_style == "Photo aérienne":
        layer = "ORTHOIMAGERY.ORTHOPHOTOS"
        image_format = "image/jpeg"
    else:
        layer = "GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2"
        image_format = "image/png"
    tile_url = (
        "https://data.geopf.fr/wmts?SERVICE=WMTS&VERSION=1.0.0&REQUEST=GetTile"
        f"&LAYER={layer}&STYLE=normal&FORMAT={image_format}&TILEMATRIXSET=PM"
        "&TILEMATRIX={z}&TILEROW={y}&TILECOL={x}"
    )
    folium.TileLayer(
        tiles=tile_url,
        attr="IGN — cartes.gouv.fr",
        name=map_style,
        max_zoom=19,
        overlay=False,
        control=False,
    ).add_to(route_map)

    folium.CircleMarker(
        vehicle_center,
        tooltip=f"Dépôt : {html.escape(depot['name'])}",
        radius=9,
        color="#9f2111",
        fill=True,
        fill_color="#c9331a",
        fill_opacity=1,
    ).add_to(route_map)
    for index, stop in enumerate(stops, start=1):
        folium.CircleMarker(
            [stop["lat"], stop["lon"]],
            tooltip=f"{index}. {html.escape(stop['name'])}",
            radius=7,
            color="#1c427f",
            fill=True,
            fill_color="#2457a7",
            fill_opacity=1,
        ).add_to(route_map)
    map_points = [vehicle_center] + [[stop["lat"], stop["lon"]] for stop in stops]
    route_map.fit_bounds(
        [
            [min(point[0] for point in map_points), min(point[1] for point in map_points)],
            [max(point[0] for point in map_points), max(point[1] for point in map_points)],
        ]
    )

    if result:
        for leg in result["legs"]:
            coordinates = leg["route"].get("geometry", {}).get("coordinates", [])
            if len(coordinates) < 2:
                continue
            color = (
                "#c9331a"
                if leg["issues"]
                else "#d39100"
                if leg["unverified"]
                else "#2457a7"
            )
            folium.PolyLine(
                [(latitude, longitude) for longitude, latitude in coordinates],
                color=color,
                weight=5,
                opacity=0.85,
                tooltip="; ".join(issue["criterion"] for issue in leg["issues"])
                or ("Contrôle partiel" if leg["unverified"] else "Itinéraire IGN"),
            ).add_to(route_map)

    return st_folium(
        route_map,
        key="route_map",
        height=720,
        width=850,
        returned_objects=["last_clicked"],
    )


def _build_gpx(legs: list[dict[str, Any]], name: str) -> str:
    coordinates: list[tuple[float, float]] = []
    for leg in legs:
        line = leg["route"].get("geometry", {}).get("coordinates", [])
        for point in line:
            coordinate = (float(point[0]), float(point[1]))
            if not coordinates or coordinates[-1] != coordinate:
                coordinates.append(coordinate)
    track_points = "\n".join(
        f'      <trkpt lat="{latitude:.7f}" lon="{longitude:.7f}"></trkpt>'
        for longitude, latitude in coordinates
    )
    safe_name = html.escape(name)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<gpx version="1.1" creator="Simulateur de tournées IGN" '
        'xmlns="http://www.topografix.com/GPX/1/1">\n'
        f"  <trk><name>{safe_name}</name><trkseg>\n{track_points}\n"
        "  </trkseg></trk>\n</gpx>\n"
    )


def _render_results(result: dict[str, Any]) -> None:
    st.subheader("Feuille de route")
    metrics = st.columns(4)
    metrics[0].metric("Distance", f"{result['distance']:.1f} km")
    metrics[1].metric("Conduite", f"{result['duration']:.0f} min")
    metrics[2].metric("Arrêts", str(len(result["order"])))
    gain = result["baseline_minutes"] - result["optimized_estimate_minutes"]
    metrics[3].metric(
        "Gain estimé",
        "—" if result["baseline_minutes"] == inf else f"{gain:+.0f} min",
    )

    issue_count = sum(len(leg["issues"]) for leg in result["legs"])
    has_unverified_legs = any(leg["unverified"] for leg in result["legs"])
    if issue_count:
        st.warning(
            f"{issue_count} restriction(s) IGN dépassée(s) sont signalées sur "
            "l’itinéraire affiché. Vérifiez les tronçons en rouge."
        )
    if has_unverified_legs:
        st.warning(
            "Le moteur IGN n’a pas exposé les attributs nécessaires pour contrôler "
            "tous les tronçons. Le gabarit n’est pas garanti : rouge = restriction relevée, "
            "orange = contrôle incomplet."
        )
    if not issue_count and not has_unverified_legs:
        st.success(
            "Aucune restriction dimensionnelle connue n’a été relevée sur les tronçons contrôlés."
        )

    st.caption(
        "Contrôle indicatif fondé sur les attributs BD TOPO® exposés par le service IGN. "
        "Il ne remplace pas la vérification réglementaire ni la signalisation sur place. "
        "Le gain compare les durées estimées de la matrice IGN."
    )
    st.dataframe(
        result["schedule"],
        hide_index=True,
        alt="Horaires, étapes et kilométrage cumulé de la tournée",
    )

    csv_buffer = io.StringIO()
    writer = csv.DictWriter(csv_buffer, fieldnames=list(result["schedule"][0]), delimiter=";")
    writer.writeheader()
    writer.writerows(result["schedule"])
    downloads = st.columns(2)
    downloads[0].download_button(
        "Télécharger la feuille CSV",
        data=csv_buffer.getvalue().encode("utf-8-sig"),
        file_name="feuille_de_route.csv",
        mime="text/csv",
        width="stretch",
    )
    downloads[1].download_button(
        "Télécharger la trace GPX",
        data=_build_gpx(result["legs"], "Tournée optimisée"),
        file_name="tournee_optimisee.gpx",
        mime="application/gpx+xml",
        width="stretch",
    )


_init_state()
st.title("Planification de tournées poids lourds")
st.caption(
    "Prototype de simulation — calcul routier sur la BD TOPO® de l’IGN, "
    "avec contrôle du gabarit et optimisation de l’ordre des livraisons."
)

left, right = st.columns([0.43, 0.57], gap="large", vertical_alignment="top")

with left:
    if st.button("Recharger l’exemple de Lyon", icon=":material/refresh:"):
        st.session_state.depot = dict(DEMO_DEPOT)
        st.session_state.stops = [
            _new_stop(stop["name"], stop["lon"], stop["lat"])
            for stop in DEMO_STOPS
        ]
        st.session_state.route_result = None
        st.rerun()

    st.subheader("Véhicule")
    st.selectbox(
        "Modèle",
        options=list(VEHICLE_PRESETS),
        key="model_choice",
        on_change=_apply_vehicle_preset,
    )
    selected_vehicle = {
        field: float(st.session_state[f"vehicle_{field}"])
        for field in VEHICLE_LABELS
    }
    st.image(
        truck_profile_svg(st.session_state.model_choice, selected_vehicle),
        width="stretch",
        alt=f"Vue de profil du camion {st.session_state.model_choice}, avec ses dimensions et poids",
    )
    vehicle: dict[str, float] = {}
    vehicle_columns = st.columns(2)
    for index, (field, (label, unit, minimum, maximum, step)) in enumerate(VEHICLE_LABELS.items()):
        with vehicle_columns[index % 2]:
            vehicle[field] = st.number_input(
                f"{label} ({unit})",
                min_value=minimum,
                max_value=maximum,
                step=step,
                key=f"vehicle_{field}",
                on_change=_mark_custom,
            )
    adr = st.checkbox(
        "Transport ADR : exclure les tunnels et voies interdites",
        key="adr",
        on_change=_invalidate_result,
    )
    st.caption("Les modèles sont préremplis avec des valeurs indicatives et restent modifiables.")

    st.subheader("Tournée")
    st.text_input("Dépôt de départ", value=st.session_state.depot["name"], disabled=True)
    address_target = st.segmented_control(
        "Ajouter comme",
        options=["Dépôt", "Livraison"],
        key="address_target",
    )
    address_query = st.text_input(
        "Rechercher une adresse",
        key="address_query",
        placeholder="Ex. 10 rue de la République, Lyon",
    )
    suggestion_lookup: dict[str, dict[str, Any]] = {}
    if len(address_query.strip()) >= 4:
        try:
            suggestions = geocode_suggestions(address_query)
        except IgnServiceError as error:
            st.error(str(error))
            suggestions = []
        for suggestion in suggestions:
            label = suggestion.get("fulltext")
            if label and suggestion.get("x") is not None and suggestion.get("y") is not None:
                suggestion_lookup[f"{label} ({suggestion['x']:.5f}, {suggestion['y']:.5f})"] = suggestion
        if suggestion_lookup:
            selected_label = st.selectbox("Suggestions IGN", options=list(suggestion_lookup))
            if st.button("Ajouter cette adresse", icon=":material/add_location_alt:"):
                selected = suggestion_lookup[selected_label]
                _add_address(
                    selected.get("fulltext", selected_label),
                    selected["x"],
                    selected["y"],
                    address_target,
                )
                st.rerun()
        else:
            st.caption("Aucune suggestion trouvée. Vérifiez l’adresse ou placez le point sur la carte.")

    with st.expander("Ajouter plusieurs adresses"):
        st.text_area(
            "Une adresse par ligne",
            key="bulk_addresses",
            height=110,
            placeholder="12 rue de la Gare, Lyon\n5 avenue des Frères Lumière, Lyon",
        )
        if st.button("Géocoder et ajouter la liste", icon=":material/library_add:"):
            lines = [line.strip() for line in st.session_state.bulk_addresses.splitlines() if line.strip()]
            if not lines:
                st.warning("Saisissez au moins une adresse.")
            elif len(lines) > 50:
                st.error("La version de démonstration accepte au maximum 50 adresses par ajout.")
            else:
                added = 0
                not_found: list[str] = []
                with st.status("Géocodage des adresses…", expanded=True) as status:
                    for address in lines:
                        results = geocode_suggestions(address)
                        if not results:
                            not_found.append(address)
                            continue
                        match = results[0]
                        _add_address(
                            match.get("fulltext", address),
                            match["x"],
                            match["y"],
                            address_target,
                        )
                        added += 1
                    status.update(label=f"{added} adresse(s) ajoutée(s)", state="complete")
                if not_found:
                    st.warning("Adresses non reconnues : " + " ; ".join(not_found))
                st.rerun()

    st.caption(f"Livraisons : {len(st.session_state.stops)}")
    if not st.session_state.stops:
        st.info("Ajoutez au moins un point de livraison pour simuler la tournée.")
    for index, stop in enumerate(list(st.session_state.stops), start=1):
        stop_columns = st.columns([0.67, 0.2, 0.13], vertical_alignment="bottom")
        stop_columns[0].markdown(f"**{index}. {stop['name']}**")
        stop_columns[0].caption(f"{stop['lat']:.5f}, {stop['lon']:.5f}")
        stop_columns[1].number_input(
            "Sur place (min)",
            min_value=0,
            max_value=480,
            step=5,
            key=f"service_{stop['id']}",
            value=int(stop["service_minutes"]),
            on_change=_update_service_time,
            args=(stop["id"],),
        )
        if stop_columns[2].button("Retirer", key=f"remove_{stop['id']}", icon=":material/delete:"):
            st.session_state.stops = [
                current for current in st.session_state.stops if current["id"] != stop["id"]
            ]
            _invalidate_result()
            st.rerun()

    st.number_input(
        "Temps sur place par défaut (min)",
        min_value=0,
        max_value=480,
        step=5,
        key="default_service",
    )
    st.time_input("Heure de départ", key="departure_time")
    st.checkbox("Retour au dépôt", key="return_to_depot", on_change=_invalidate_result)
    map_target = st.segmented_control(
        "Un clic sur la carte ajoute un",
        options=["Dépôt", "Livraison"],
        key="map_target",
    )

    can_optimize = st.session_state.depot is not None and bool(st.session_state.stops)
    optimize_clicked = st.button(
        "Optimiser la tournée",
        type="primary",
        icon=":material/route:",
        width="stretch",
        disabled=not can_optimize,
    )

    current_vehicle = {
        field: float(st.session_state[f"vehicle_{field}"])
        for field in VEHICLE_LABELS
    }
    current_depot = st.session_state.depot
    current_stops = st.session_state.stops
    current_return = st.session_state.return_to_depot
    current_departure = st.session_state.departure_time
    current_adr = st.session_state.adr
    signature = _input_signature(
        current_depot,
        current_stops,
        current_vehicle,
        current_adr,
        current_return,
        current_departure,
    )

    if optimize_clicked:
        st.session_state.route_result = None
        points = [(current_depot["lon"], current_depot["lat"])] + [
            (stop["lon"], stop["lat"]) for stop in current_stops
        ]
        groups = constraint_groups(current_vehicle, current_adr)
        with st.status("Calcul des itinéraires routiers IGN…", expanded=True) as status:
            progress = st.progress(0.0, text="Préparation de la matrice des trajets")

            def update_matrix_progress(done: int, total: int) -> None:
                if total:
                    progress.progress(done / total, text=f"Paires de points : {done}/{total}")

            try:
                costs, distances = build_cost_matrix(
                    points,
                    groups,
                    get_road_leg,
                    current_return,
                    update_matrix_progress,
                )
                order, optimized_minutes = optimize_tour(
                    costs,
                    len(current_stops),
                    current_return,
                )
                baseline_path = route_path(list(range(1, len(current_stops) + 1)), current_return)
                baseline_minutes = path_cost(baseline_path, costs)

                leg_pairs = list(zip(route_path(order, current_return), route_path(order, current_return)[1:]))
                legs: list[dict[str, Any]] = []
                detailed_costs = [row[:] for row in costs]
                detailed_distances = [row[:] for row in distances]
                for index, (start, end) in enumerate(leg_pairs, start=1):
                    status.update(
                        label=f"Contrôle des tronçons {index}/{len(leg_pairs)}…",
                        state="running",
                    )
                    route, issues, unverified = choose_leg_route(
                        points[start],
                        points[end],
                        groups,
                        get_road_leg,
                        current_vehicle,
                        current_adr,
                    )
                    detailed_costs[start][end] = float(route["duration"])
                    detailed_distances[start][end] = float(route["distance"])
                    legs.append(
                        {
                            "start": start,
                            "end": end,
                            "route": route,
                            "issues": issues,
                            "unverified": unverified,
                        }
                    )

                schedule = build_schedule(
                    order,
                    detailed_costs,
                    detailed_distances,
                    current_depot["name"],
                    current_stops,
                    current_departure,
                    current_return,
                )
                total_distance = sum(float(leg["route"]["distance"]) for leg in legs)
                total_duration = sum(float(leg["route"]["duration"]) for leg in legs)
                st.session_state.route_result = {
                    "signature": signature,
                    "order": order,
                    "legs": legs,
                    "schedule": schedule,
                    "distance": total_distance,
                    "duration": total_duration,
                    "baseline_minutes": baseline_minutes,
                    "optimized_estimate_minutes": optimized_minutes,
                }
                status.update(label="Tournée calculée", state="complete", expanded=False)
            except (IgnServiceError, ValueError) as error:
                status.update(label="Calcul impossible", state="error", expanded=True)
                st.error(str(error))

result = st.session_state.route_result
if result and "optimized_estimate_minutes" not in result:
    st.session_state.route_result = None
    result = None
if result and result["signature"] != signature:
    result = None

with right:
    map_style = st.segmented_control(
        "Fond de carte",
        options=["Plan IGN", "Photo aérienne"],
        key="map_style",
    )
    click_result = _route_map(current_depot, current_stops, result, map_style)
    clicked = click_result.get("last_clicked") if click_result else None
    if clicked:
        coordinate = (round(float(clicked["lng"]), 6), round(float(clicked["lat"]), 6))
        if coordinate != st.session_state.get("last_map_click"):
            st.session_state.last_map_click = coordinate
            label = f"Point carte {coordinate[1]:.5f}, {coordinate[0]:.5f}"
            _add_address(label, coordinate[0], coordinate[1], map_target)
            st.rerun()
    st.caption(
        "Cliquez sur la carte pour ajouter un point. "
        "Les marqueurs bleus sont les livraisons; le marqueur rouge est le dépôt."
    )

if result:
    _render_results(result)
    if any(leg["issues"] for leg in result["legs"]):
        with st.expander("Restrictions relevées sur les tronçons"):
            for leg in result["legs"]:
                for issue in leg["issues"]:
                    st.write(
                        f"**{issue['road']}** — {issue['criterion']} : "
                        f"véhicule {issue['vehicle_value']} / limite {issue['road_limit']}"
                    )

st.divider()
st.caption(
    "Prototype limité à une tournée à la fois. L’API IGN accepte au plus trois contraintes "
    "par requête; plusieurs combinaisons sont testées et les attributs disponibles sont contrôlés. "
    "Le traitement de 600/1 200 tournées et la sectorisation Gillet–Miller restent à intégrer."
)
