from dataclasses import asdict

from engines.physics import MODEL_VERSION, SURFACES, Atmosphere, Launch, PhysicsOptions, simulate
from engines.physics.clubs import estimate_spin
from packages.contracts.metrics import Metric, MetricStatus

from .models import SimulationSettings

OBSERVABLES = {
    "speed_m_s": ("m/s", "speed_m_s", "speed_uncertainty_m_s"),
    "angle_deg": ("°", "angle_deg", "angle_uncertainty_deg"),
    "departure_s": ("s", "departure_s", None),
    "launch_x_m": ("m", "x_m", None),
    "launch_y_m": ("m", "y_m", None),
}
FLIGHT_METRICS = {
    "carry_m": "m",
    "total_m": "m",
    "apex_m": "m",
    "flight_time_s": "s",
    "landing_angle_deg": "°",
    "landing_speed_m_s": "m/s",
    "roll_m": "m",
    "bounce_m": "m",
    "lateral_m": "m",
}
ADVANCED_METRICS = {
    "club_speed_m_s": "m/s",
    "smash_factor": "1",
    "backspin_rpm": "tr/min",
    "spin_axis_deg": "°",
    "azimuth_deg": "°",
    "club_path_deg": "°",
    "face_angle_deg": "°",
    "attack_angle_deg": "°",
    "dynamic_loft_deg": "°",
    "face_to_path_deg": "°",
}
PLANE_HYPOTHESIS = "Le centre de balle reste dans le plan vertical calibré."
SIMULATION_METHOD = "Intégration RK4 du vol et modèle dissipatif du sol"


def _metric(
    unit: str,
    status: MetricStatus,
    method: str,
    version: str,
    *,
    value: int | float | None = None,
    uncertainty: float | None = None,
    assumptions: tuple[str, ...] | list[str] = (),
    quality: tuple[str, ...] | list[str] = (),
) -> dict:
    return Metric(
        value=value, unit=unit, status=status, uncertainty=uncertainty, method=method,
        algorithm_version=version, assumptions=list(assumptions), quality=list(quality),
    ).model_dump()


def _unavailable_reason(vision: dict) -> str:
    messages = [item["message"] for item in vision.get("measurement_issues", [])]
    if vision.get("reason"):
        messages.append(vision["reason"])
    return " ".join(dict.fromkeys(messages)) or "Les images ne suffisent pas à déterminer le départ."


def _observation_metrics(vision: dict, calibration: dict | None) -> dict:
    launch = vision.get("launch") if vision["status"] == "ok" else None
    version = vision["version"]
    method = vision["method"]
    reason = _unavailable_reason(vision)
    metrics = {}
    quality = vision.get("quality", {})
    indicator = quality.get("indicator")
    label = {"usable": "exploitable", "limited": "limité", "insufficient": "insuffisant"}.get(indicator)
    flags = [f"Suivi : {label}"] if label else []
    if quality.get("manual_corrections"):
        flags.append("Points corrigés manuellement")
    approximate_plane = calibration is not None and calibration["camera"].get("model") == "homography"
    if approximate_plane:
        flags.append("Repères pointés manuellement. Biais optique et erreur d’échelle non quantifiés.")
    auto = vision.get("automatic")
    if auto:
        flags.append("Vue latérale supposée. Incertitudes locales hors perspective, inclinaison et erreur de cadence.")
        if auto.get("scale_m_per_px"):
            metrics["scale_m_per_px"] = _metric(
                "m/px", "ESTIMATED", "Diamètre apparent médian de la balle immobile", auto["version"],
                value=auto["scale_m_per_px"], uncertainty=auto["scale_uncertainty_m_per_px"],
                quality=flags, assumptions=auto["assumptions"][:2],
            )
        if auto.get("estimated_fps"):
            metrics["estimated_fps"] = _metric(
                "i/s", "ESTIMATED", "Cohérence des métadonnées et des intervalles vidéo", auto["version"],
                value=auto["estimated_fps"], quality=flags, assumptions=auto["assumptions"][-1:],
            )
    for metric_id, (unit, source, uncertainty_key) in OBSERVABLES.items():
        if auto and not launch and metric_id == "angle_deg" and auto.get("angle_deg") is not None:
            metrics[metric_id] = _metric(
                unit, "ESTIMATED", "Direction initiale observée dans le plan de l’image", auto["version"],
                value=auto["angle_deg"], uncertainty=auto["angle_uncertainty_deg"],
                assumptions=auto["assumptions"][:1], quality=flags,
            )
            continue
        if not launch or launch.get(source) is None:
            metrics[metric_id] = _metric(unit, "UNAVAILABLE", method, version, quality=[reason])
            continue
        uncertainty = launch.get(uncertainty_key) if uncertainty_key else None
        assumptions = list(auto["assumptions"]) if auto else [PLANE_HYPOTHESIS]
        if approximate_plane:
            assumptions.append("Perspective d’un rectangle mesuré, distorsion de l’objectif non corrigée.")
        if metric_id == "departure_s" and launch.get("departure_interval_s"):
            start, end = launch["departure_interval_s"]
            departure = launch["departure_s"]
            uncertainty = max(abs(departure - start), abs(end - departure))
            assumptions.append("Incertitude temporelle issue de la fenêtre d’observation.")
        metrics[metric_id] = _metric(
            unit, "ESTIMATED", "Ajustement latéral par le diamètre apparent" if auto else method,
            auto["version"] if auto else version, value=launch[source],
            uncertainty=uncertainty, assumptions=assumptions, quality=flags,
        )
    if "frames" in vision:
        metrics["point_count"] = _metric(
            "images", "MEASURED", "Comptage des observations acceptées", version,
            value=sum(bool(frame["accepted"]) for frame in vision["frames"]), quality=flags,
        )
    trace = vision.get("observed")
    candidate = quality.get("departure_candidate")
    if not trace and candidate:
        metrics["departure_frame"] = _metric(
            "image", "ESTIMATED", "Première disparition persistante du centre clair immobile", version,
            value=candidate["interval_frames"][1] + 1,
            assumptions=["La disparition correspond au départ de la balle."],
            quality=["Départ probable sans confirmation par une trajectoire en mouvement."],
        )
    if trace is not None:
        metrics["observed_distance_px"] = _metric(
            "px", "MEASURED", "Distance entre le centre initial et le dernier centre retenu dans l’image",
            version, value=trace["distance_px"], quality=flags,
        )
        event = trace.get("departure_frame")
        if event is not None:
            metrics["departure_frame"] = _metric(
                "image", "ESTIMATED", "Première image du changement au point de départ",
                version, value=event + 1, quality=flags,
            )
    for name, unit in ADVANCED_METRICS.items():
        metrics[name] = _metric(
            unit, "UNAVAILABLE", "Mesure absente en configuration monoculaire latérale", version,
            quality=["Aucune donnée de capture exploitable pour ce paramètre."],
        )
    return metrics


def compose_result(vision: dict, calibration: dict | None, settings: SimulationSettings, club: dict) -> dict:
    metrics = _observation_metrics(vision, calibration)
    simulations = {}
    reason = _unavailable_reason(vision)
    launch = vision.get("launch") if vision["status"] == "ok" else None
    auto = vision.get("automatic")
    reference = estimate_spin(club["category"], launch, club["id"])
    if reference:
        vision = {**vision, "club_reference": reference}
    spin_note = "Trois hypothèses de rotation définies dans le mode expert."
    if settings.spin_source == "club" and reference:
        settings = settings.model_copy(update={"spin_rpms": reference["spin_rpms"]})
        spin_note = reference["assumption"]
        metrics["backspin_rpm"] = _metric(
            "tr/min", "ESTIMATED", "Rapport rotation/vitesse de référence du club", reference["version"],
            value=settings.spin_rpms[1], assumptions=[spin_note],
            quality=["Rotation non observée, variabilité individuelle inconnue. Les variantes ±30 % sont illustratives."],
        )
    can_simulate = settings.spin_source == "manual" or reference is not None
    if launch and not can_simulate:
        reason = "La rotation de cette frappe ne peut pas être estimée pour ce club. La vitesse et l’angle restent disponibles."
    if launch is not None and (calibration is not None or auto) and can_simulate:
        options = PhysicsOptions(drag_coefficient=settings.drag_coefficient, lift_scale=settings.lift_scale)
        atmosphere = Atmosphere(**settings.model_dump(exclude={
            "surface", "spin_rpms", "revision", "spin_source", "drag_coefficient", "lift_scale",
        }))
        height_m = calibration["tee_height_mm"] / 1000 if calibration else 0.0
        diameter_m = calibration["camera"]["ball_diameter_mm"] / 1000 if calibration else auto["ball_diameter_m"]
        try:
            for name, rpm in zip(("low", "medium", "high"), settings.spin_rpms, strict=True):
                initial = Launch(
                    speed_m_s=launch["speed_m_s"], elevation_deg=launch["angle_deg"],
                    height_m=height_m, spin_rpm=rpm, diameter_m=diameter_m,
                )
                result = asdict(simulate(initial, atmosphere=atmosphere, surface=SURFACES[settings.surface], options=options))
                result["spin_rpm"] = rpm
                result["assumptions"] = (
                    *result["assumptions"], "Conditions initiales issues de la projection latérale",
                    "Azimut et inclinaison de l’axe supposés nuls", "Masse standard de la balle", spin_note,
                )
                if auto:
                    result["assumptions"] = (*result["assumptions"], *auto["assumptions"], "Départ supposé au sol.")
                    result["quality_flags"] = (*result["quality_flags"], "Échelle et projection latérale approximatives.")
                if calibration and calibration["camera"].get("model") == "homography":
                    result["assumptions"] = (*result["assumptions"], "Échelle issue d’un rectangle dans le plan de frappe.")
                    result["quality_flags"] = (*result["quality_flags"], "Biais de calibration planaire non quantifiés.")
                simulations[name] = result
        except ValueError as exc:
            reason = str(exc)
            simulations.clear()
    scenario = simulations.get("medium")
    for name, unit in FLIGHT_METRICS.items():
        if name == "lateral_m" and not settings.wind_z_m_s:
            metrics[name] = _metric(
                unit, "UNAVAILABLE", "Direction horizontale inconnue", MODEL_VERSION,
                quality=["La vue de côté ne permet pas de déterminer la déviation latérale."],
            )
            continue
        metrics[name] = (
            _metric(
                unit, "SIMULATED", SIMULATION_METHOD, scenario["model_version"], value=scenario[name],
                assumptions=scenario["assumptions"], quality=scenario["quality_flags"],
            )
            if scenario is not None else
            _metric(unit, "UNAVAILABLE", SIMULATION_METHOD, MODEL_VERSION, quality=[reason])
        )
    return {
        "vision": vision, "simulations": simulations, "metrics": metrics,
        "simulation_settings": settings.model_dump(mode="json", exclude={"revision"}),
    }
