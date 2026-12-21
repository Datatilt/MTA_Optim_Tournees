from datetime import time
from math import inf

import pytest

from tour import build_schedule, optimize_order, path_cost, route_path


def test_exact_optimizer_finds_best_open_route():
    costs = [
        [0, 2, 1, 8],
        [inf, 0, 2, 1],
        [inf, 5, 0, 2],
        [inf, 1, 5, 0],
    ]

    order = optimize_order(costs, stop_count=3, return_to_depot=False)

    assert order == [2, 3, 1]
    assert path_cost(route_path(order, False), costs) == 4


def test_exact_optimizer_includes_return_to_depot():
    costs = [
        [0, 1, 7],
        [4, 0, 1],
        [1, 5, 0],
    ]

    order = optimize_order(costs, stop_count=2, return_to_depot=True)

    assert order == [1, 2]
    assert path_cost(route_path(order, True), costs) == 3


def test_optimizer_reports_unreachable_route():
    with pytest.raises(ValueError, match="Aucun ordre"):
        optimize_order([[0, inf], [inf, 0]], stop_count=1, return_to_depot=False)


def test_schedule_adds_a_45_minute_break_before_exceeding_driving_limit():
    costs = [
        [0, 250, 40],
        [0, 0, 40],
        [0, 0, 0],
    ]
    distances = [
        [0, 200, 30],
        [0, 0, 30],
        [0, 0, 0],
    ]
    stops = [
        {"name": "Livraison A", "service_minutes": 10},
        {"name": "Livraison B", "service_minutes": 0},
    ]

    schedule = build_schedule(
        [1, 2],
        costs,
        distances,
        "Dépôt",
        stops,
        time(7, 0),
        return_to_depot=False,
    )

    pause = next(row for row in schedule if row["Étape"] == "Pause réglementaire")
    second_delivery = next(row for row in schedule if row["Étape"] == "Livraison 2")
    assert pause["Lieu"] == "En route (position estimée)"
    assert pause["Arrivée"] == "11:40"
    assert pause["Départ"] == "12:25"
    assert pause["Km cumulés"] == 215.0
    assert second_delivery["Arrivée"] == "12:45"
