"""
    This module provides functions for planning routes and tours using the IGN services.
    It includes vehicle presets, route auditing, cost matrix building, and tour optimization.
    It handles constraints based on vehicle dimensions and ADR (dangerous goods) restrictions.
"""


from __future__ import annotations

from typing import Any, Callable, Sequence

from ign_services import NoRouteError, UnsupportedConstraintError
from tour import optimize_order, path_cost, route_path


VEHICLE_PRESETS: dict[str, dict[str, float]] = {
    "Porteur 19 t": {
        "height": 3.6,
        "width": 2.55,
        "length": 10.0,
        "gross_weight": 19.0,
        "axle_weight": 11.5,
    },
    "Porteur 26 t": {
        "height": 4.0,
        "width": 2.55,
        "length": 12.0,
        "gross_weight": 26.0,
        "axle_weight": 12.0,
    },
    "Semi-remorque": {
        "height": 4.0,
        "width": 2.55,
        "length": 16.5,
        "gross_weight": 40.0,
        "axle_weight": 12.0,
    },
    "Train routier 44 t": {
        "height": 4.0,
        "width": 2.55,
        "length": 18.75,
        "gross_weight": 44.0,
        "axle_weight": 12.0,
    },
    "Personnalisé": {
        "height": 3.6,
        "width": 2.55,
        "length": 10.0,
        "gross_weight": 19.0,
        "axle_weight": 11.5,
    },
}

RESTRICTIONS = (
    ("restriction_de_hauteur", "height", "hauteur"),
    ("restriction_de_largeur", "width", "largeur"),
    ("restriction_de_longueur", "length", "longueur"),
    ("restriction_de_poids_total", "gross_weight", "poids total"),
    ("restriction_de_poids_par_essieu", "axle_weight", "poids par essieu"),
)


def _banned_below(field: str, limit: float) -> dict[str, Any]:
    """
        Creates a constraint dictionary for a banned restriction below a certain limit.

        Args:
            field (str): The field name for the restriction.
            limit (float): The limit value for the restriction.
        
        Returns:
            dict[str, Any]: A dictionary representing the constraint.
    """
    return {
        "constraintType": "banned",
        "key": field,
        "operator": "<",
        "value": limit,
    }


def constraint_groups(
    vehicle: dict[str, float], adr: bool
) -> list[tuple[dict[str, Any], ...]]:
    """
        Generates a list of constraint groups based on vehicle dimensions and ADR status.

        Args:
            vehicle (dict[str, float]): A dictionary containing vehicle dimensions and weights.
            adr (bool): A boolean indicating if the vehicle carries dangerous goods (ADR).
        
        Returns:
            list[tuple[dict[str, Any], ...]]: A list of tuples, each containing constraint dictionaries.
    """
    height, width, length, gross, axle = (
        _banned_below(field, vehicle[vehicle_key])
        for field, vehicle_key, _ in RESTRICTIONS
    )
    if not adr:
        return [(height, width, length), (gross, axle)]

    tunnel = {
        "constraintType": "banned",
        "key": "waytype",
        "operator": "=",
        "value": "tunnel",
    }
    dangerous_goods = {
        "constraintType": "banned",
        "key": "matieres_dangereuses_interdites",
        "operator": "=",
        "value": "vrai",
    }
    return [
        (height, width, tunnel),
        (gross, axle, tunnel),
        (length, dangerous_goods, tunnel),
    ]


def audit_route(
    route: dict[str, Any], vehicle: dict[str, float], adr: bool
) -> list[dict[str, Any]]:
    """
        Audits a given route for any violations of vehicle constraints and ADR restrictions.

        Args:
            route (dict[str, Any]): The route information containing portions and steps.
            vehicle (dict[str, float]): A dictionary containing vehicle dimensions and weights.
            adr (bool): A boolean indicating if the vehicle carries dangerous goods (ADR).
        
        Returns:
            list[dict[str, Any]]: A list of issues found in the route, each represented as a dictionary.
    """
    issues: list[dict[str, Any]] = []
    portions = route.get("portions", [])
    for portion in portions:
        for step in portion.get("steps", []):
            attributes = step.get("attributes", {})
            road_name = (
                attributes.get("name")
                or attributes.get("nom_1_gauche")
                or attributes.get("nom_1_droite")
                or "Tronçon sans nom"
            )
            geometry = step.get("geometry", {}).get("coordinates", [])
            for field, vehicle_key, label in RESTRICTIONS:
                raw_limit = attributes.get(field)
                if raw_limit is None or str(raw_limit).strip() == "":
                    continue
                try:
                    road_limit = float(str(raw_limit).replace(",", "."))
                except ValueError:
                    continue
                if road_limit > 0 and vehicle[vehicle_key] > road_limit + 1e-6:
                    issues.append(
                        {
                            "road": road_name,
                            "criterion": label,
                            "vehicle_value": vehicle[vehicle_key],
                            "road_limit": road_limit,
                            "geometry": geometry,
                        }
                    )

            if adr:
                restriction = str(
                    attributes.get("matieres_dangereuses_interdites", "")
                ).strip().lower()
                if restriction in {"vrai", "true", "1", "v", "t", "yes"}:
                    issues.append(
                        {
                            "road": road_name,
                            "criterion": "matières dangereuses interdites",
                            "vehicle_value": "ADR",
                            "road_limit": "interdit",
                            "geometry": geometry,
                        }
                    )
    return issues


def build_cost_matrix(
    points: Sequence[tuple[float, float]],
    groups: Sequence[tuple[dict[str, Any], ...]],
    fetch_leg: Callable[..., dict[str, Any]],
    return_to_depot: bool,
    on_progress: Callable[[int, int], None] | None = None,
) -> tuple[list[list[float]], list[list[float]]]:
    """
        Builds a cost matrix for the given points based on the provided constraint groups.

        Args:
            points (Sequence[tuple[float, float]]): A sequence of coordinate tuples representing the points.
            groups (Sequence[tuple[dict[str, Any], ...]]): A sequence of constraint groups.
            fetch_leg (Callable[..., dict[str, Any]]): A function to fetch route information between two points.
            return_to_depot (bool): Whether to include return trips to the depot in the cost matrix.
            on_progress (Callable[[int, int], None] | None): An optional callback function to report progress.
        
        Returns:
            tuple[list[list[float]], list[list[float]]]: Two matrices representing costs and distances between points.
    """
    size = len(points)
    costs = [[0.0 if start == end else float("inf") for end in range(size)] for start in range(size)]
    distances = [[0.0 if start == end else float("inf") for end in range(size)] for start in range(size)]
    destinations = range(1, size)
    pairs = [
        (start, end)
        for start in range(size)
        for end in destinations
        if start != end
    ]
    if return_to_depot:
        pairs.extend((start, 0) for start in range(1, size))

    total = len(pairs)
    completed = 0
    for start, end in pairs:
        candidates: list[dict[str, Any]] = []
        for constraints in groups:
            try:
                candidates.append(
                    fetch_leg(points[start], points[end], constraints, include_details=False)
                )
            except NoRouteError:
                pass
            except UnsupportedConstraintError:
                break
        if candidates:
            fastest = min(candidates, key=lambda route: float(route["duration"]))
            costs[start][end] = float(fastest["duration"])
            distances[start][end] = float(fastest["distance"])
        else:
            try:
                fallback = fetch_leg(points[start], points[end], (), include_details=False)
            except NoRouteError:
                fallback = None
            if fallback:
                costs[start][end] = float(fallback["duration"])
                distances[start][end] = float(fallback["distance"])
        completed += 1
        if on_progress:
            on_progress(completed, total)

    return costs, distances


def choose_leg_route(
    start: tuple[float, float],
    end: tuple[float, float],
    groups: Sequence[tuple[dict[str, Any], ...]],
    fetch_leg: Callable[..., dict[str, Any]],
    vehicle: dict[str, float],
    adr: bool,
) -> tuple[dict[str, Any], list[dict[str, Any]], bool]:
    """
        Chooses the best route between two points based on the provided constraint groups and vehicle specifications.

        Args:
            start (tuple[float, float]): The starting point as a tuple of (longitude, latitude).
            end (tuple[float, float]): The ending point as a tuple of (longitude, latitude).
            groups (Sequence[tuple[dict[str, Any], ...]]): A sequence of constraint groups.
            fetch_leg (Callable[..., dict[str, Any]]): A function to fetch route information between two points.
            vehicle (dict[str, float]): A dictionary containing vehicle dimensions and weights.
            adr (bool): A boolean indicating if the vehicle carries dangerous goods (ADR).

        Returns:
            tuple[dict[str, Any], list[dict[str, Any]], bool]: The selected route, any issues found, and a verification flag.
    """
    candidates: list[tuple[dict[str, Any], list[dict[str, Any]], bool]] = []
    for constraints in groups:
        try:
            route = fetch_leg(start, end, constraints, include_details=True)
        except NoRouteError:
            continue
        except UnsupportedConstraintError:
            break
        constraints_applied = bool(constraints) and route.get("resource") == "bdtopo-pgr"
        candidates.append((route, audit_route(route, vehicle, adr), constraints_applied))
    if not candidates:
        route = fetch_leg(start, end, (), include_details=True)
        candidates.append((route, audit_route(route, vehicle, adr), False))
    selected_route, issues, constraints_applied = min(
        candidates,
        key=lambda candidate: (
            len(candidate[1]),
            float(candidate[0]["duration"]),
        ),
    )
    step_attributes = [
        step.get("attributes", {})
        for portion in selected_route.get("portions", [])
        for step in portion.get("steps", [])
    ]
    required_attributes = {field for field, _, _ in RESTRICTIONS}
    if adr:
        required_attributes.add("matieres_dangereuses_interdites")
    verified = (
        constraints_applied
        and selected_route.get("resource") == "bdtopo-pgr"
        and bool(step_attributes)
        and all(required_attributes.issubset(attributes) for attributes in step_attributes)
    )
    return selected_route, issues, not verified


def optimize_tour(
    costs: Sequence[Sequence[float]],
    stop_count: int,
    return_to_depot: bool,
) -> tuple[list[int], float]:
    """
        Optimizes the order of stops in a tour based on the provided cost matrix.

        Args:
            costs (Sequence[Sequence[float]]): A matrix representing the costs between stops.
            stop_count (int): The number of stops in the tour.
            return_to_depot (bool): Whether the tour should return to the starting point.   
        
        Returns:
            tuple[list[int], float]: The optimized order of stops and the total cost of the tour.
    """
    order = optimize_order(costs, stop_count, return_to_depot)
    total_minutes = path_cost(route_path(order, return_to_depot), costs)
    return order, total_minutes
