"""
    This module provides functions to interact with the IGN 
    (Institut national de l'information géographique et forestière) 
    services for geocoding and routing.
    It calls the :
    - IGN geocoding service to get address suggestions 
    based on a query and the 
    - IGN routing service to calculate routes 
    between two geographical points, considering optional constraints.

    It handles errors and exceptions that may arise from the IGN services,
    such as no route found, unsupported constraints, or invalid responses.

    It uses caching to store results for a specified time to reduce the 
    number of requests made to the IGN services.

    It also provides coordinates for the start and end points of the route,
    distances, durations, and geometrics necessary for mapping and navigation purposes.
"""

from __future__ import annotations

import json
import time
from typing import Any

import requests
import streamlit as st


GEOCODING_URL = "https://data.geopf.fr/geocodage/completion/"
ROUTING_URL = "https://data.geopf.fr/navigation/itineraire"
ROUTE_ATTRIBUTES = (
    "name",
    "nature",
    "restriction_de_hauteur",
    "restriction_de_largeur",
    "restriction_de_longueur",
    "restriction_de_poids_total",
    "restriction_de_poids_par_essieu",
    "matieres_dangereuses_interdites",
    "nom_1_gauche",
    "nom_1_droite",
)


class IgnServiceError(RuntimeError):
    pass


class NoRouteError(IgnServiceError):
    pass


class UnsupportedConstraintError(IgnServiceError):
    pass


def _read_response(response: requests.Response, service_name: str) -> dict[str, Any]:
    """
        Reads the response from the IGN service and handles errors.

        Args:
            response (requests.Response): The response object from the IGN service.
            service_name (str): The name of the IGN service being called.
        
        Returns:
            dict[str, Any]: The JSON data from the response if successful.
    """
    if response.status_code == 404:
        raise NoRouteError(f"Aucun itinéraire trouvé par le service IGN ({service_name}).")
    try:
        data = response.json()
    except requests.exceptions.JSONDecodeError as error:
        raise IgnServiceError(f"Réponse JSON invalide du service IGN ({service_name}).") from error
    if not isinstance(data, dict):
        raise IgnServiceError(f"Format de réponse inattendu du service IGN ({service_name}).")
    message = data.get("error", {}).get("message", "") if isinstance(data.get("error"), dict) else ""
    if response.status_code == 404 or "no path found" in str(message).lower():
        raise NoRouteError(f"Aucun itinéraire trouvé par le service IGN ({service_name}).")
    if "user value key is not available" in str(message).lower():
        raise UnsupportedConstraintError(
            "Le moteur IGN utilisé dans cette zone ne prend pas en charge les contraintes "
            "de gabarit demandées."
        )
    try:
        response.raise_for_status()
    except requests.HTTPError as error:
        details = f" : {message}" if message else ""
        raise IgnServiceError(
            f"Le service IGN ({service_name}) a répondu HTTP {response.status_code}{details}."
        ) from error
    return data


@st.cache_data(ttl=3600, max_entries=1000, show_spinner=False)
def geocode_suggestions(query: str) -> list[dict[str, Any]]:
    """"
        Fetches address suggestions from the IGN geocoding service based on a query.

        Args:
            query (str): The address query string.
        
        Returns:
            list[dict[str, Any]]: A list of address suggestion dictionaries.
    """
    if len(query.strip()) < 4:
        return []
    time.sleep(0.11)
    try:
        response = requests.get(
            GEOCODING_URL,
            params={
                "text": query.strip(),
                "terr": "METROPOLE,DOMTOM",
                "type": "StreetAddress",
                "maximumResponses": 8,
            },
            timeout=(5, 15),
        )
    except requests.RequestException as error:
        raise IgnServiceError("Impossible de joindre le service d’adresses IGN.") from error
    data = _read_response(response, "adresses")
    results = data.get("results", [])
    if not isinstance(results, list):
        raise IgnServiceError("Le service d’adresses IGN a renvoyé un format inattendu.")
    return results


@st.cache_data(ttl=86400, max_entries=25000, show_spinner=False)
def get_road_leg(
    start: tuple[float, float],
    end: tuple[float, float],
    constraints: tuple[dict[str, Any], ...],
    include_details: bool = False,
) -> dict[str, Any]:

    """
        Calculates a road route between two geographical points using the IGN routing service.

        Args:
            start (tuple[float, float]): The starting point as a tuple of (longitude, latitude).
            end (tuple[float, float]): The ending point as a tuple of (longitude, latitude).
            constraints (tuple[dict[str, Any], ...]): A tuple of constraint dictionaries.
            include_details (bool): Whether to include detailed information in the response.

        Returns:
            dict[str, Any]: A dictionary containing the route information.
    """
    time.sleep(0.21)
    params: dict[str, Any] = {
        "resource": "bdtopo-pgr",
        "start": f"{start[0]:.7f},{start[1]:.7f}",
        "end": f"{end[0]:.7f},{end[1]:.7f}",
        "profile": "car",
        "optimization": "fastest",
        "geometryFormat": "geojson",
        "getSteps": str(include_details).lower(),
        "getBbox": str(include_details).lower(),
        "distanceUnit": "kilometer",
        "timeUnit": "minute",
        "crs": "EPSG:4326",
        "returnGeometry": str(include_details).lower(),
    }
    if constraints:
        params["constraints"] = "|".join(
            json.dumps(constraint, separators=(",", ":")) for constraint in constraints
        )
    if include_details:
        params["waysAttributes"] = "|".join(ROUTE_ATTRIBUTES)

    try:
        response = requests.get(ROUTING_URL, params=params, timeout=(5, 45))
        data = _read_response(response, "calcul routier")
    except (NoRouteError, UnsupportedConstraintError):
        if constraints:
            raise
        fallback_params = dict(params)
        fallback_params["resource"] = "bdtopo-osrm"
        if include_details:
            fallback_params["waysAttributes"] = "name"
        else:
            fallback_params.pop("waysAttributes", None)
        time.sleep(0.21)
        try:
            response = requests.get(ROUTING_URL, params=fallback_params, timeout=(5, 45))
        except requests.RequestException as error:
            raise IgnServiceError(
                "Impossible de joindre le service de calcul routier IGN."
            ) from error
        data = _read_response(response, "calcul routier OSRM")
    except requests.RequestException as error:
        raise IgnServiceError("Impossible de joindre le service de calcul routier IGN.") from error
    if "error" in data or "distance" not in data or "duration" not in data:
        message = data.get("message") or data.get("error") or "aucun itinéraire exploitable"
        raise NoRouteError(f"Le service IGN n’a pas trouvé de passage : {message}")
    try:
        distance = float(data["distance"])
        duration = float(data["duration"])
    except (TypeError, ValueError) as error:
        raise IgnServiceError("Distance ou durée invalide dans la réponse de l’IGN.") from error
    if distance < 0 or duration < 0:
        raise IgnServiceError("Distance ou durée négative dans la réponse de l’IGN.")
    return data
