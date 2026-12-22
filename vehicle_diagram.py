from __future__ import annotations

from html import escape


def truck_profile_svg(model: str, vehicle: dict[str, float]) -> str:
    if model == "Semi-remorque":
        cargo = (
            '<rect x="57" y="82" width="237" height="71" rx="3" class="cargo"/>'
            '<path d="M294 144h35v13h-35z" class="frame"/>'
            '<path d="M324 119h39l31 26v14h-70z" class="cab"/>'
            '<path d="M354 124h8l22 19h-30z" class="window"/>'
            '<circle cx="226" cy="160" r="13" class="tire"/>'
            '<circle cx="254" cy="160" r="13" class="tire"/>'
            '<circle cx="282" cy="160" r="13" class="tire"/>'
            '<circle cx="339" cy="160" r="13" class="tire"/>'
            '<circle cx="373" cy="160" r="13" class="tire"/>'
            '<text x="175" y="124" class="cargo-label">SEMI-REMORQUE</text>'
        )
    elif model == "Train routier 44 t":
        cargo = (
            '<rect x="54" y="82" width="110" height="71" rx="3" class="cargo"/>'
            '<rect x="180" y="82" width="125" height="71" rx="3" class="cargo"/>'
            '<path d="M164 145h16v8h-16zM305 144h27v13h-27z" class="frame"/>'
            '<path d="M327 119h36l31 26v14h-67z" class="cab"/>'
            '<path d="M354 124h8l22 19h-30z" class="window"/>'
            '<circle cx="111" cy="160" r="13" class="tire"/>'
            '<circle cx="141" cy="160" r="13" class="tire"/>'
            '<circle cx="248" cy="160" r="13" class="tire"/>'
            '<circle cx="278" cy="160" r="13" class="tire"/>'
            '<circle cx="340" cy="160" r="13" class="tire"/>'
            '<circle cx="373" cy="160" r="13" class="tire"/>'
            '<text x="231" y="124" class="cargo-label">TRACTEUR</text>'
            '<text x="108" y="124" class="cargo-label">REMORQUE</text>'
        )
    else:
        cargo = (
            '<rect x="72" y="82" width="247" height="71" rx="3" class="cargo"/>'
            '<path d="M319 119h40l31 26v14h-71z" class="cab"/>'
            '<path d="M350 124h9l22 19h-31z" class="window"/>'
            '<circle cx="142" cy="160" r="13" class="tire"/>'
            '<circle cx="179" cy="160" r="13" class="tire"/>'
            '<circle cx="216" cy="160" r="13" class="tire"/>'
            '<circle cx="339" cy="160" r="13" class="tire"/>'
            '<circle cx="372" cy="160" r="13" class="tire"/>'
            f'<text x="195" y="122" class="cargo-label">{escape(model.upper())}</text>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 460 226" role="img">
  <title>Vue de profil du véhicule : {escape(model)}</title>
  <defs>
    <marker id="arrow" markerWidth="7" markerHeight="7" refX="3.5" refY="3.5"
      orient="auto-start-reverse" markerUnits="strokeWidth">
      <path d="M0 0L7 3.5L0 7z" fill="#c9331a"/>
    </marker>
    <style>
      .cargo {{ fill:#fbfaf8; stroke:#272727; stroke-width:3; }}
      .cab {{ fill:#fbfaf8; stroke:#272727; stroke-width:3; stroke-linejoin:round; }}
      .window {{ fill:#e7eef2; stroke:#272727; stroke-width:2; }}
      .frame {{ fill:#272727; }}
      .tire {{ fill:#171717; stroke:#fff; stroke-width:2; }}
      .hub {{ fill:#a6a6a6; }}
      .measure {{ stroke:#c9331a; stroke-width:1.8; marker-start:url(#arrow); marker-end:url(#arrow); }}
      .guide {{ stroke:#c9331a; stroke-width:1; stroke-dasharray:3 3; }}
      .dimension {{ font:600 12px Arial,sans-serif; fill:#303030; }}
      .cargo-label {{ font:700 12px Arial,sans-serif; fill:#303030; text-anchor:middle; }}
      .summary {{ font:600 11px Arial,sans-serif; fill:#454545; }}
    </style>
  </defs>
  <rect x="1" y="1" width="458" height="224" rx="10" fill="#fff"/>
  <text x="18" y="23" class="dimension">H {vehicle["height"]:.2f} m</text>
  <text x="442" y="23" text-anchor="end" class="dimension">l {vehicle["width"]:.2f} m</text>
  <text x="230" y="23" text-anchor="middle" class="summary">
    {vehicle["gross_weight"]:g} t · {vehicle["axle_weight"]:g} t / essieu
  </text>
  <line x1="47" y1="82" x2="70" y2="82" class="guide"/>
  <line x1="47" y1="154" x2="70" y2="154" class="guide"/>
  <line x1="47" y1="85" x2="47" y2="151" class="measure"/>
  {cargo}
  <line x1="57" y1="183" x2="401" y2="183" class="measure"/>
  <line x1="57" y1="164" x2="57" y2="187" class="guide"/>
  <line x1="401" y1="164" x2="401" y2="187" class="guide"/>
  <text x="229" y="204" text-anchor="middle" class="dimension">
    Longueur : {vehicle["length"]:.2f} m · Vue illustrative, non à l’échelle
  </text>
</svg>"""
