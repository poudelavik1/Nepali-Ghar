"""Seismic design coefficients for preliminary NBC 105:2025 equivalent-static analysis.

    T1   = 1.25 x kt x H^(3/4)                                cl. 5.1.2, 5.1.3
    Ch   = spectral shape for the soil type, Ta = 0 for ESM   cl. 4.1.2, equation 4.1(2), Table 4-1
    C    = Ch(T1) x Z x I                                     cl. 4.1.1
    Cd   = C / (R_mu x Omega_u)       ultimate limit state    cl. 6.1.1
    Cd_s = 0.20 C / Omega_s           serviceability          cl. 4.2, 6.1.2
    k    = 1 (T <= 0.5 s) ... 2 (T >= 2.5 s)                  cl. 6.3

The site values (zone factor, soil type, importance factor) can be set per house in the brief:
seismic_zone, soil_type, importance. These values come from the 2020 edition; check against NBC 105:2025.
"""


def spectral_shape(T, sp, esm=True):
    """Ch(T), equation 4.1(2). sp = {Ta, Tc, alpha, K}; Ta = 0 for the Equivalent Static Method."""
    Ta = 0.0 if esm else sp["Ta"]
    Tc, a = sp["Tc"], sp["alpha"]
    if T < Ta:
        return 1 + (a - 1) * T / Ta
    if T <= Tc:
        return a
    T = min(T, 6.0)
    Td = sp["Td"]
    return a * Tc / T if T < Td else a * Tc * Td / T**2


def height_exponent(T):
    """k, cl. 6.3"""
    if T <= 0.5:
        return 1.0
    if T >= 2.5:
        return 2.0
    return 1.0 + (T - 0.5) / 2.0


def nbc105(b, height=None):
    """NBC 105 design coefficients for the building. height = H in m (default: floors x floor height)."""
    S = b.rules.get("seismic")
    if not S:
        return None
    br = b.brief
    Z = br.seismic_zone or S["zone_factor"]
    soil = (br.soil_type or S["soil_type"]).upper()
    I = br.importance or S["importance_factor"]
    sp = S["spectral_shape"][soil]
    H = height if height is not None else br.floors * b.rules["floor_height"]
    T1 = S.get("period_amplification", 1.25) * S["kt"] * H ** 0.75
    Ch = spectral_shape(T1, sp, esm=True)
    C = Ch * Z * I
    Cd_uls = C / (S["ductility_uls"] * S["overstrength_uls"])
    Cd_sls = S.get("sls_factor", 0.2) * C / S["overstrength_sls"]
    return {"code": S.get("code", "NBC 105"), "Z": Z, "soil": soil, "I": I, "H": H, "T1": T1, "Ch": Ch, "C": C,
            "Cd_uls": Cd_uls, "Cd_sls": Cd_sls, "k": height_exponent(T1), "ecc": S.get("eccentricity", 0.1),
            "R_mu": S["ductility_uls"], "omega_u": S["overstrength_uls"], "omega_s": S["overstrength_sls"],
            "drift_uls": S.get("drift_uls", 0.025), "drift_sls": S.get("drift_sls", 0.006),
            "live": S.get("live_factor", 0.3), "live_storage": S.get("live_factor_storage", 0.6),
            "roof_live_in_weight": S.get("roof_live_in_weight", 0.0),
            "cracked": S.get("cracked_stiffness", {"beam": 0.35, "column": 0.70, "shear": 0.40})}
