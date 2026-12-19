"""Reference spin-to-speed ratios for conditional full-swing scenarios."""

from dataclasses import dataclass
from math import tau

VERSION = "club-spin/1.0"


@dataclass(frozen=True)
class ClubReference:
    representative: str
    speed_m_s: float
    spin_rad_s: float

    def estimate(self, speed_m_s: float, angle_deg: float) -> tuple[float, float, float] | None:
        fraction = speed_m_s / self.speed_m_s
        if not (0.45 <= fraction <= 1.35 and 1 <= angle_deg <= 55):
            return None
        # The existing simulation interface accepts explicit revolutions per minute.
        rpm = fraction * self.spin_rad_s * 60 / tau
        if rpm * 1.30 > 14000:
            return None
        return tuple(round(rpm * factor / 50) * 50 for factor in (0.70, 1.00, 1.30))


# Trackman Tour Averages 2023, published in 2024. See docs/AUTOMATIC_ANALYSIS.md.
REFERENCES = {
    key: ClubReference(name, mph * 0.44704, rpm * tau / 60)
    for key, name, mph, rpm in (
        ("DRIVER", "Driver", 171, 2545),
        ("WOOD", "Bois 3", 162, 3663),
        ("wood-5", "Bois 5", 156, 4322),
        ("HYBRID", "Hybride", 149, 4587),
        ("iron-3", "Fer 3", 145, 4404),
        ("iron-4", "Fer 4", 140, 4782),
        ("iron-5", "Fer 5", 135, 5280),
        ("iron-6", "Fer 6", 130, 6204),
        ("IRON", "Fer 7", 123, 7124),
        ("iron-8", "Fer 8", 118, 8078),
        ("iron-9", "Fer 9", 112, 8793),
        ("WEDGE", "Pitching wedge", 104, 9316),
    )
}


def estimate_spin(category: str, launch: dict | None, club_id: str = "") -> dict | None:
    reference = REFERENCES.get(club_id, REFERENCES.get(category))
    if reference is None or launch is None:
        return None
    scenarios = reference.estimate(launch["speed_m_s"], launch["angle_deg"])
    if scenarios is None:
        return None
    return {
        "category": category, "representative": reference.representative,
        "reference_speed_m_s": reference.speed_m_s, "reference_spin_rad_s": reference.spin_rad_s,
        "spin_rpms": scenarios, "version": VERSION,
        "assumption": (f"Rotation estimée à partir de la vitesse projetée et du rapport rotation/vitesse "
                       f"du club de référence ({reference.representative}, Trackman 2023). Plein coup supposé."),
    }
