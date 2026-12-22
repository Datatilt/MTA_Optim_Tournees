from vehicle_diagram import truck_profile_svg


VEHICLE = {
    "height": 3.6,
    "width": 2.55,
    "length": 10.0,
    "gross_weight": 19.0,
    "axle_weight": 11.5,
}


def test_truck_diagram_includes_selected_vehicle_dimensions_and_weights():
    svg = truck_profile_svg("Porteur 19 t", VEHICLE)

    assert "<svg" in svg
    assert "PORTEUR 19 T" in svg
    assert "H 3.60 m" in svg
    assert "l 2.55 m" in svg
    assert "Longueur : 10.00 m" in svg
    assert "19 t" in svg
    assert "11.5 t / essieu" in svg


def test_truck_diagram_changes_body_for_semitrailer_and_road_train():
    semitrailer = truck_profile_svg("Semi-remorque", VEHICLE)
    road_train = truck_profile_svg("Train routier 44 t", VEHICLE)

    assert "SEMI-REMORQUE" in semitrailer
    assert road_train.count('class="cargo"') == 2
