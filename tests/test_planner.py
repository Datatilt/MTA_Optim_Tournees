"""
    Tests for the planner module, which includes functions for route auditing, cost matrix building,
    and leg route selection based on vehicle constraints and ADR regulations.
    These tests ensure that the planner correctly handles various scenarios, including constraint grouping, 
    route auditing for vehicle restrictions, and the selection of leg routes with appropriate fallbacks 
    when constraints are unsupported or routes are unreachable.
    The tests use pytest for assertions and exception handling, verifying that the planner functions
    behave as expected under different conditions.
"""

from ign_services import NoRouteError, UnsupportedConstraintError
from planner import audit_route, build_cost_matrix, choose_leg_route, constraint_groups


VEHICLE = {
    "height": 3.6,
    "width": 2.55,
    "length": 10.0,
    "gross_weight": 19.0,
    "axle_weight": 11.5,
}


def test_constraint_groups_respect_ign_limit_and_cover_vehicle_restrictions():
    """
        Tests the constraint grouping function to ensure that it respects the IGN service's limit of 3
        constraints per request and that it covers all relevant vehicle restrictions.
        It verifies that the generated groups of constraints do not exceed the maximum allowed size and that
        all relevant vehicle restrictions are covered.
        The test checks that the constraint groups are correctly formed and that the keys of the constraints
        match the expected set of vehicle restrictions.
    """
    groups = constraint_groups(VEHICLE, adr=True)

    assert all(len(group) <= 3 for group in groups)
    keys = {constraint["key"] for group in groups for constraint in group}
    assert keys == {
        "restriction_de_hauteur",
        "restriction_de_largeur",
        "restriction_de_longueur",
        "restriction_de_poids_total",
        "restriction_de_poids_par_essieu",
        "matieres_dangereuses_interdites",
        "waytype",
    }


def test_audit_flags_exceeded_height_and_adr_prohibition():
    """
        Tests the route auditing function to ensure that it correctly flags exceeded height restrictions
        and ADR prohibitions for dangerous goods.
        It verifies that the audit function identifies issues related to vehicle height and ADR regulations
        based on the provided route data.
        The test checks that the identified issues match the expected criteria for height and ADR violations.
    """
    route = {
        "portions": [
            {
                "steps": [
                    {
                        "attributes": {
                            "name": "Rue du test",
                            "restriction_de_hauteur": "3.2",
                            "matieres_dangereuses_interdites": "vrai",
                        },
                        "geometry": {"coordinates": [[2.0, 48.0], [2.1, 48.1]]},
                    }
                ]
            }
        ]
    }

    issues = audit_route(route, VEHICLE, adr=True)

    assert [issue["criterion"] for issue in issues] == [
        "hauteur",
        "matières dangereuses interdites",
    ]


def test_choose_leg_uses_unconstrained_fallback_and_marks_it_unverified():
    def fake_fetch(start, end, constraints, include_details=False):
        if constraints:
            raise UnsupportedConstraintError("not supported here")
        return {
            "resource": "bdtopo-osrm",
            "distance": 2.0,
            "duration": 5.0,
            "geometry": {"type": "LineString", "coordinates": [[2.0, 48.0], [2.1, 48.1]]},
            "portions": [],
        }

    route, issues, unverified = choose_leg_route(
        (2.0, 48.0),
        (2.1, 48.1),
        constraint_groups(VEHICLE, adr=False),
        fake_fetch,
        VEHICLE,
        adr=False,
    )

    assert route["resource"] == "bdtopo-osrm"
    assert issues == []
    assert unverified


def test_unconstrained_pgr_route_is_not_reported_as_gabarit_verified():
    def fake_fetch(start, end, constraints, include_details=False):
        if constraints:
            raise NoRouteError("no constrained route")
        return {
            "resource": "bdtopo-pgr",
            "distance": 2.0,
            "duration": 5.0,
            "geometry": {"type": "LineString", "coordinates": [[2.0, 48.0], [2.1, 48.1]]},
            "portions": [
                {
                    "steps": [
                        {
                            "attributes": {
                                "restriction_de_hauteur": "",
                                "restriction_de_largeur": "",
                                "restriction_de_longueur": "",
                                "restriction_de_poids_total": "",
                                "restriction_de_poids_par_essieu": "",
                            }
                        }
                    ]
                }
            ],
        }

    _, issues, unverified = choose_leg_route(
        (2.0, 48.0),
        (2.1, 48.1),
        constraint_groups(VEHICLE, adr=False),
        fake_fetch,
        VEHICLE,
        adr=False,
    )

    assert issues == []
    assert unverified


def test_cost_matrix_retries_without_unsupported_constraints():
    def fake_fetch(start, end, constraints, include_details=False):
        if constraints:
            raise UnsupportedConstraintError("not supported here")
        return {"distance": 4.0, "duration": 8.0}

    costs, distances = build_cost_matrix(
        [(2.0, 48.0), (2.1, 48.1)],
        constraint_groups(VEHICLE, adr=False),
        fake_fetch,
        return_to_depot=False,
    )

    assert costs[0][1] == 8.0
    assert distances[0][1] == 4.0
