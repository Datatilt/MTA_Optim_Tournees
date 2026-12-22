"""
    This module provides functions for optimizing delivery tours and building schedules.
    It includes functions to calculate the optimal order of stops based on distance and time,
    taking into account driving regulations such as mandatory breaks.
    It also provides a function to build a detailed schedule for the tour, including arrival and departure times,
    cumulative distances, and time spent at each stop.  
"""

from __future__ import annotations

from datetime import datetime, time, timedelta
from itertools import permutations
from math import inf
from typing import Any, Sequence


BREAK_AFTER_MINUTES = 270
BREAK_MINUTES = 45


def route_path(order: Sequence[int], return_to_depot: bool) -> list[int]:
    """
        Constructs the full path of the tour based on the order of stops and 
        whether to return to the point of deposit.
        The path starts at the deposit (0), visits each stop in the specified order, 
        and optionally returns to the deposit at the end.

        Args:
            order (Sequence[int]): The order of stops to visit.
            return_to_depot (bool): Whether to return to the deposit after the last stop.

        Returns:
            list[int]: The full path of the tour, including the deposit and stops.
    """
    path = [0, *order]
    if return_to_depot:
        path.append(0)
    return path


def path_cost(path: Sequence[int], costs: Sequence[Sequence[float]]) -> float:
    """
        Calculates the total cost of a given path based on the provided cost matrix.

        Args:
            path (Sequence[int]): The sequence of stops in the path.
            costs (Sequence[Sequence[float]]): A 2D list representing the cost between each pair of stops.

        Returns:
            float: The total cost of traveling along the specified path.
    """
    return sum(costs[start][end] for start, end in zip(path, path[1:]))


def optimize_order(
    costs: Sequence[Sequence[float]],
    stop_count: int,
    return_to_depot: bool,
    exact_limit: int = 8,
) -> list[int]:
    """
        Optimizes the order of stops for a delivery tour based on the provided cost matrix.

        Args:
            costs (Sequence[Sequence[float]]): A 2D list representing the cost between each pair of stops.
            stop_count (int): The number of stops to visit.
            return_to_depot (bool): Whether to return to the deposit after the last stop.
            exact_limit (int): The maximum number of stops for which an exact solution will be computed.

        Returns:
            list[int]: The optimized order of stops.
    """
    if stop_count < 1:
        raise ValueError("La tournée doit contenir au moins un arrêt.")

    stops = list(range(1, stop_count + 1))
    if stop_count <= exact_limit:
        candidates = permutations(stops)
        best_order: tuple[int, ...] | None = None
        best_cost = inf
        for candidate in candidates:
            cost = path_cost(route_path(candidate, return_to_depot), costs)
            if cost < best_cost:
                best_order = candidate
                best_cost = cost
        if best_order is None or best_cost == inf:
            raise ValueError("Aucun ordre de passage ne relie tous les arrêts.")
        return list(best_order)

    remaining = set(stops)
    order: list[int] = []
    current = 0
    while remaining:
        next_stop = min(remaining, key=lambda stop: costs[current][stop])
        if costs[current][next_stop] == inf:
            raise ValueError("Aucun ordre de passage ne relie tous les arrêts.")
        order.append(next_stop)
        remaining.remove(next_stop)
        current = next_stop

    original_order = list(stops)
    if path_cost(route_path(original_order, return_to_depot), costs) < path_cost(
        route_path(order, return_to_depot), costs
    ):
        order = original_order

    improved = True
    while improved:
        improved = False
        best_cost = path_cost(route_path(order, return_to_depot), costs)
        for start in range(len(order) - 1):
            for end in range(start + 1, len(order)):
                candidate = order[:start] + list(reversed(order[start : end + 1])) + order[end + 1 :]
                candidate_cost = path_cost(route_path(candidate, return_to_depot), costs)
                if candidate_cost < best_cost:
                    order = candidate
                    best_cost = candidate_cost
                    improved = True
                    break
            if improved:
                break
    if path_cost(route_path(order, return_to_depot), costs) == inf:
        raise ValueError("Aucun ordre de passage ne relie tous les arrêts.")
    return order


def build_schedule(
    order: Sequence[int],
    costs: Sequence[Sequence[float]],
    distances: Sequence[Sequence[float]],
    depot_name: str,
    stops: Sequence[dict[str, Any]],
    departure: time,
    return_to_depot: bool,
) -> list[dict[str, Any]]:
    """
        Builds a detailed schedule for the delivery tour based on the optimized order of stops,
        the cost and distance matrices, and the departure time.

        Args:
            order (Sequence[int]): The optimized order of stops.
            costs (Sequence[Sequence[float]]): A 2D list representing the cost between each pair of stops.
            distances (Sequence[Sequence[float]]): A 2D list representing the distance between each pair of stops.
            depot_name (str): The name of the depot.
            stops (Sequence[dict[str, Any]]): A list of dictionaries containing information about each stop.
            departure (time): The departure time from the depot.
            return_to_depot (bool): Whether to return to the depot after the last stop.

        Returns:
            list[dict[str, Any]]: A list of dictionaries representing the schedule, including arrival and departure times,
            cumulative distances, and time spent at each stop.  
    """
    path = route_path(order, return_to_depot)
    current_time = datetime.combine(datetime.today().date(), departure)
    cumulative_km = 0.0
    driving_since_break = 0.0
    schedule: list[dict[str, Any]] = [
        {
            "Étape": "Départ",
            "Lieu": depot_name,
            "Arrivée": "—",
            "Départ": current_time.strftime("%H:%M"),
            "Km cumulés": 0.0,
            "Temps sur place": "—",
        }
    ]

    for start, end in zip(path, path[1:]):
        drive_minutes = costs[start][end]
        leg_distance = distances[start][end]
        remaining_minutes = drive_minutes
        while remaining_minutes > 1e-9:
            minutes_to_break = BREAK_AFTER_MINUTES - driving_since_break
            if minutes_to_break <= 1e-9:
                location = depot_name if start == 0 else stops[start - 1]["name"]
                break_end = current_time + timedelta(minutes=BREAK_MINUTES)
                schedule.append(
                    {
                        "Étape": "Pause réglementaire",
                        "Lieu": location,
                        "Arrivée": current_time.strftime("%H:%M"),
                        "Départ": break_end.strftime("%H:%M"),
                        "Km cumulés": round(cumulative_km, 1),
                        "Temps sur place": "45 min",
                    }
                )
                current_time = break_end
                driving_since_break = 0.0
                continue

            driving_now = min(remaining_minutes, minutes_to_break)
            current_time += timedelta(minutes=driving_now)
            driving_since_break += driving_now
            remaining_minutes -= driving_now
            if drive_minutes > 0:
                cumulative_km += leg_distance * driving_now / drive_minutes

            if remaining_minutes > 1e-9:
                break_end = current_time + timedelta(minutes=BREAK_MINUTES)
                schedule.append(
                    {
                        "Étape": "Pause réglementaire",
                        "Lieu": "En route (position estimée)",
                        "Arrivée": current_time.strftime("%H:%M"),
                        "Départ": break_end.strftime("%H:%M"),
                        "Km cumulés": round(cumulative_km, 1),
                        "Temps sur place": "45 min",
                    }
                )
                current_time = break_end
                driving_since_break = 0.0

        if drive_minutes <= 0:
            cumulative_km += leg_distance

        if end == 0:
            schedule.append(
                {
                    "Étape": "Retour dépôt",
                    "Lieu": depot_name,
                    "Arrivée": current_time.strftime("%H:%M"),
                    "Départ": "—",
                    "Km cumulés": round(cumulative_km, 1),
                    "Temps sur place": "—",
                }
            )
            continue

        stop = stops[end - 1]
        arrival = current_time
        service_minutes = int(stop.get("service_minutes", 0))
        current_time += timedelta(minutes=service_minutes)
        schedule.append(
            {
                "Étape": f"Livraison {end}",
                "Lieu": stop["name"],
                "Arrivée": arrival.strftime("%H:%M"),
                "Départ": current_time.strftime("%H:%M"),
                "Km cumulés": round(cumulative_km, 1),
                "Temps sur place": f"{service_minutes} min",
            }
        )

    return schedule
