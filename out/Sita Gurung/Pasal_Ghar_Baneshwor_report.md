# Pasal Ghar Baneshwor

- Plot: 10.00 x 16.00 m (5.03 aana), **S-facing**, use: **mixed**, 3 floors + terrace/mumty
- Setbacks: top 2.00 m (neighbour, N), right 2.00 m (neighbour, E), bottom 1.50 m (road, S), left 2.00 m (neighbour, W)
- House shape: rectangle
- Windows allowed on: bottom, left, right, top; inner bays lit by: none needed
- Finish standard, false ceiling pvc, kitchen open, Vastu prefer
- Design level: **standard**

## Seismic design coefficients (NBC 105:2025, Equivalent Static Method)

- Site: zone factor Z = 0.35 (Table 4-5), soil type D (cl. 4.1.3), importance factor I = 1.0 (Table 4-6) - **confirm these for the actual site**
- Period: T1 = 1.25 x 0.075 x H^0.75 = 0.487 s with H = 9.00 m (cl. 5.1.2, 5.1.3)
- Spectral shape Ch(T1) = 2.250, elastic spectrum C(T1) = Ch Z I = 0.7875 (cl. 4.1)
- Ultimate limit state: Cd = C / (R_mu x Omega_u) = 0.7875 / (4 x 1.5) = **0.1313** (cl. 6.1.1, Table 5-2 RC moment frame)
- Serviceability limit state: Cd = 0.20 C / Omega_s = **0.1260** (cl. 4.2, 6.1.2)
- Height exponent k = 1.00 (cl. 6.3); accidental eccentricity +/- 0.05 b (cl. 5.7)
- Cracked sections (cl. 3.4, Table 3-1): beams 0.35 EcIg, columns 0.7 EcIg, shear 0.4 EcAw
- Seismic weight: DL + 0.3 LL (0.6 for storage), roof live nil (cl. 5.2, Table 5-1); combinations 1.2DL + 1.5LL, DL + lambda LL + E (cl. 3.6.1)
- Check in ETABS: inter-storey drift <= 0.025 (ULS, deflections x R_mu) and <= 0.006 (SLS) (cl. 5.6), irregularities (cl. 5.5)
- Values from NBC 105:2020 - check against NBC 105:2025. The ETABS model (built through the ETABS API) uses all of these.

## Open land, parking and garden

- Open land outside the house and the road right-of-way: 85.0 m2
- Parking: none

## Cost estimate (planning level, NPR)

| Item | NPR |
|---|---:|
| structure finish | 12,802,327 |
| false ceiling | 145,379 |
| modular kitchen | 350,000 |
| open terrace | 320,366 |
| light wells | 0 |
| contingency | 1,361,807 |
| total | 14,979,879 |

Built-up: 2,695 sq ft; budget NPR 15,000,000

## Finish x false-ceiling options (NPR lakh, same plan)

| Finish \ Ceiling | none | PVC | gypsum | wooden |
|---|---:|---:|---:|---:|
| basic | 108.9 ✓ | 110.5 ✓ | 110.9 ✓ | 115.5 ✓ |
| standard | 148.2 ✓ | **149.8** ✓ | 150.1 | 154.8 |
| premium | 211.9 | 213.5 | 213.8 | 218.5 |

## Rooms

| Floor | Room | Size | Zone | Vastu |
|---|---|---|---|---|
| GROUND FLOOR | passage4_F0 | 9'-10" x 13'-3" | NE |  |
| GROUND FLOOR | passage2_F0 | 9'-10" x 13'-3" | NW |  |
| GROUND FLOOR | shop1_F0 | 9'-10" x 27'-9" | SE | 0 |
| GROUND FLOOR | stair_F0 | 9'-10" x 14'-6" | SW | 3 |
| GROUND FLOOR | store1_F0 | 9'-10" x 6'-7" | W | 2 |
| GROUND FLOOR | toilet1_F0 | 9'-10" x 6'-7" | NW | 3 |
| FIRST FLOOR | dining1_F1 | 9'-10" x 13'-3" | E | 2 |
| FIRST FLOOR | guest_bed1_F1 | 9'-10" x 13'-3" | NW | 3 |
| FIRST FLOOR | kitchen1_F1 | 9'-10" x 13'-3" | NE | -5 |
| FIRST FLOOR | living1_F1 | 9'-10" x 14'-6" | SE | 0 |
| FIRST FLOOR | lobby1_F1 | 9'-10" x 6'-7" | W | 0 |
| FIRST FLOOR | stair_F1 | 9'-10" x 14'-6" | SW | 3 |
| FIRST FLOOR | toilet1_F1 | 9'-10" x 6'-7" | W | 2 |
| SECOND FLOOR | bed1_F2 | 9'-10" x 13'-3" | NE | -2 |
| SECOND FLOOR | family1_F2 | 9'-10" x 20'-6" | E | 2 |
| SECOND FLOOR | lobby1_F2 | 9'-10" x 7'-3" | SE | 0 |
| SECOND FLOOR | master_bed1_F2 | 9'-10" x 13'-3" | W | 2 |
| SECOND FLOOR | stair_F2 | 9'-10" x 14'-6" | SW | 3 |
| SECOND FLOOR | toilet1_F2 | 9'-10" x 6'-7" | NW | 3 |
| SECOND FLOOR | toilet2_F2 | 9'-10" x 6'-7" | NW | 3 |
| TERRACE FLOOR | open_terrace1_F3 | 9'-10" x 6'-7" | W |  |
| TERRACE FLOOR | open_terrace2_F3 | 9'-10" x 13'-3" | NW |  |
| TERRACE FLOOR | open_terrace3_F3 | 9'-10" x 14'-6" | SE |  |
| TERRACE FLOOR | open_terrace4_F3 | 9'-10" x 13'-3" | E |  |
| TERRACE FLOOR | open_terrace5_F3 | 9'-10" x 6'-7" | NE |  |
| TERRACE FLOOR | puja1_F3 | 9'-10" x 6'-7" | NE | 5 |
| TERRACE FLOOR | stair_F3 | 9'-10" x 14'-6" | SW | 3 |
| TERRACE FLOOR | store1_F3 | 9'-10" x 6'-7" | W | 2 |

## Issues

- **info** (VastuAgent): Vastu: kitchen1_F1 is in NE zone (score -5). Accepted because code/daylight/structure rules come first.
- **info** (VastuAgent): Vastu: bed1_F2 is in NE zone (score -2). Accepted because code/daylight/structure rules come first.
- **warning** (DaylightAgent): family1_F2: window 2.40 m wide is short of the 2.50 m target for a well-lit room.
- **warning** (StructureAgent): 1 shop(s) with open shutters on the ground floor under walled floors = soft-storey risk. Keep the rear and side infill walls full height, avoid removing walls later, and run a proper NBC 105 analysis (ETABS / OpenSeesPy).
- **info** (StructureAgent): Stair core sits in a corner bay: if the stair walls are RCC, check torsional irregularity.

## Agent log (all rounds)

```
===== design round 1 =====
[SiteAgent] Road on: bottom (S, 6.0 m). Plot is S-facing.
[SiteAgent] Plot 10.00 x 16.00 m = 160.0 m2 = 5.03 aana.
[SiteAgent] Building height ~9.0 m (3 floors + mumty) -> neighbour setback 2.0 m (mixed).
[SiteAgent] bottom main road 6.0 m (right-of-way 6.0 m): 1.5 m setback.
[SiteAgent] Windows allowed on: top (N, neighbour), right (E, neighbour), bottom (S, road), left (W, neighbour).
[SiteAgent] Buildable area after setbacks: 6.00 x 12.50 m.
[StructureAgent] Stair bay: equal bays were too short for a dog-legged stair -> one row of bays made 4.43 m for the stair, the others 4.04 m.
[StructureAgent] Column grid 3 x 4 lines, bays 3.00 x 4.03/4.04/4.43 m, 12 columns, initial size 350 mm. Same grid on every floor (no floating columns).
[DaylightAgent] Every bay has an outside wall where windows are allowed.
[ProgramAgent] Mixed use: 1 shop(s) along the road, separate residential stair with its own door from the road. Floors above are residential.
[ProgramAgent] GROUND FLOOR: stair_F0, shop1_F0, toilet1_F0, store1_F0
[ProgramAgent] FIRST FLOOR: lobby1_F1, living1_F1, kitchen1_F1, dining1_F1, toilet1_F1, guest_bed1_F1, stair_F1
[ProgramAgent] SECOND FLOOR: master_bed1_F2, toilet1_F2, bed1_F2, toilet2_F2, lobby1_F2, family1_F2, stair_F2
[ProgramAgent] TERRACE FLOOR: puja1_F3, store1_F3, stair_F3
[LayoutAgent] 2 leftover bay(s) merged into living/dining/family spaces (open plan).
[LayoutAgent] Layout solved (optimal, objective 484). Stair bay (0, 0) on all floors.
[VastuAgent] Main door on S-facing road wall, toward E end (avoid SW).
[VastuAgent] Vastu: 15/18 rooms in a preferred zone.
[VastuAgent] INFO: Vastu: kitchen1_F1 is in NE zone (score -5). Accepted because code/daylight/structure rules come first.
[VastuAgent] INFO: Vastu: bed1_F2 is in NE zone (score -2). Accepted because code/daylight/structure rules come first.
[AccessAgent] 13 doors placed with clash-free swings; stair entered at its floor-level end on 3 floor(s) through an opening (no door onto the flights).
[AccessAgent] 1 unused passage bay(s) turned into shop godown / study / store rooms.
[AccessAgent] ERROR: toilet1_F0 (GROUND FLOOR) cannot be reached from the entrance.
[AccessAgent] ERROR: passage2_F0 (GROUND FLOOR) cannot be reached from the entrance.
[AccessAgent] 14 doors placed with clash-free swings; stair entered at its floor-level end on 3 floor(s) through an opening (no door onto the flights).
[DaylightAgent] WARNING: family1_F2: window 2.40 m wide is short of the 2.50 m target for a well-lit room.
[DaylightAgent] Placed 11 windows (20% of floor area target, plus extra windows on every other allowed outside wall) and 4 toilet ventilators; north/east walls preferred, west avoided.
[OutdoorAgent] Parking share: 85.0 m2 of open / setback land outside the right-of-way >= 20% of the plot (32.0 m2) OK.
[CodeCheckAgent] Ground coverage 47% (max 70%) OK.
[CodeCheckAgent] FAR 1.56 (max 1.75) OK. Built-up 250.4 m2.
[CodeCheckAgent] Light plane: 9.0 m <= 18.0 m OK.
[CodeCheckAgent] All bylaw / NBC 206 checks passed.
[StructureAgent] WARNING: 1 shop(s) with open shutters on the ground floor under walled floors = soft-storey risk. Keep the rear and side infill walls full height, avoid removing walls later, and run a proper NBC 105 analysis (ETABS / OpenSeesPy).
[StructureAgent] INFO: Stair core sits in a corner bay: if the stair walls are RCC, check torsional irregularity.
[StructureAgent] Frame check done (preliminary, not a substitute for analysis).
[CostAgent] Estimate: 2,695 sq ft built-up, premium finish, wooden ceiling -> NPR 218.5 lakh (incl. contingency).
[CostAgent] Over budget with premium + wooden ceiling. Best fit: standard finish + pvc ceiling = NPR 149.8 lakh.
[CostAgent] Within budget (NPR 150.0 lakh), margin NPR 0.2 lakh.
[Orchestrator] Door/route problem in this layout -> re-solving with another layout (seed 18) before changing the program.
===== design round 2 =====
[SiteAgent] Road on: bottom (S, 6.0 m). Plot is S-facing.
[SiteAgent] Plot 10.00 x 16.00 m = 160.0 m2 = 5.03 aana.
[SiteAgent] Building height ~9.0 m (3 floors + mumty) -> neighbour setback 2.0 m (mixed).
[SiteAgent] bottom main road 6.0 m (right-of-way 6.0 m): 1.5 m setback.
[SiteAgent] Windows allowed on: top (N, neighbour), right (E, neighbour), bottom (S, road), left (W, neighbour).
[SiteAgent] Buildable area after setbacks: 6.00 x 12.50 m.
[StructureAgent] Stair bay: equal bays were too short for a dog-legged stair -> one row of bays made 4.43 m for the stair, the others 4.04 m.
[StructureAgent] Column grid 3 x 4 lines, bays 3.00 x 4.03/4.04/4.43 m, 12 columns, initial size 350 mm. Same grid on every floor (no floating columns).
[DaylightAgent] Every bay has an outside wall where windows are allowed.
[ProgramAgent] Mixed use: 1 shop(s) along the road, separate residential stair with its own door from the road. Floors above are residential.
[ProgramAgent] GROUND FLOOR: stair_F0, shop1_F0, toilet1_F0, store1_F0
[ProgramAgent] FIRST FLOOR: lobby1_F1, living1_F1, kitchen1_F1, dining1_F1, toilet1_F1, guest_bed1_F1, stair_F1
[ProgramAgent] SECOND FLOOR: master_bed1_F2, toilet1_F2, bed1_F2, toilet2_F2, lobby1_F2, family1_F2, stair_F2
[ProgramAgent] TERRACE FLOOR: puja1_F3, store1_F3, stair_F3
[LayoutAgent] 2 leftover bay(s) merged into living/dining/family spaces (open plan).
[LayoutAgent] Layout solved (optimal, objective 484). Stair bay (0, 0) on all floors.
[VastuAgent] Main door on S-facing road wall, toward E end (avoid SW).
[VastuAgent] Vastu: 15/18 rooms in a preferred zone.
[VastuAgent] INFO: Vastu: kitchen1_F1 is in NE zone (score -5). Accepted because code/daylight/structure rules come first.
[VastuAgent] INFO: Vastu: bed1_F2 is in NE zone (score -2). Accepted because code/daylight/structure rules come first.
[AccessAgent] 13 doors placed with clash-free swings; stair entered at its floor-level end on 3 floor(s) through an opening (no door onto the flights).
[AccessAgent] 2 unused passage bay(s) turned into shop godown / study / store rooms.
[AccessAgent] ERROR: passage2_F0 (GROUND FLOOR): no door position whose swing is clear of other doors and the stair.
[AccessAgent] ERROR: passage2_F0 (GROUND FLOOR) cannot be reached from the entrance.
[AccessAgent] 14 doors placed with clash-free swings; stair entered at its floor-level end on 3 floor(s) through an opening (no door onto the flights).
[DaylightAgent] WARNING: family1_F2: window 2.40 m wide is short of the 2.50 m target for a well-lit room.
[DaylightAgent] Placed 11 windows (20% of floor area target, plus extra windows on every other allowed outside wall) and 4 toilet ventilators; north/east walls preferred, west avoided.
[OutdoorAgent] Parking share: 85.0 m2 of open / setback land outside the right-of-way >= 20% of the plot (32.0 m2) OK.
[CodeCheckAgent] Ground coverage 47% (max 70%) OK.
[CodeCheckAgent] FAR 1.56 (max 1.75) OK. Built-up 250.4 m2.
[CodeCheckAgent] Light plane: 9.0 m <= 18.0 m OK.
[CodeCheckAgent] All bylaw / NBC 206 checks passed.
[StructureAgent] WARNING: 1 shop(s) with open shutters on the ground floor under walled floors = soft-storey risk. Keep the rear and side infill walls full height, avoid removing walls later, and run a proper NBC 105 analysis (ETABS / OpenSeesPy).
[StructureAgent] INFO: Stair core sits in a corner bay: if the stair walls are RCC, check torsional irregularity.
[StructureAgent] Frame check done (preliminary, not a substitute for analysis).
[CostAgent] Estimate: 2,695 sq ft built-up, premium finish, wooden ceiling -> NPR 218.5 lakh (incl. contingency).
[CostAgent] Over budget with premium + wooden ceiling. Best fit: standard finish + pvc ceiling = NPR 149.8 lakh.
[CostAgent] Within budget (NPR 150.0 lakh), margin NPR 0.2 lakh.
[Orchestrator] Door/route problem in this layout -> re-solving with another layout (seed 35) before changing the program.
===== design round 3 =====
[SiteAgent] Road on: bottom (S, 6.0 m). Plot is S-facing.
[SiteAgent] Plot 10.00 x 16.00 m = 160.0 m2 = 5.03 aana.
[SiteAgent] Building height ~9.0 m (3 floors + mumty) -> neighbour setback 2.0 m (mixed).
[SiteAgent] bottom main road 6.0 m (right-of-way 6.0 m): 1.5 m setback.
[SiteAgent] Windows allowed on: top (N, neighbour), right (E, neighbour), bottom (S, road), left (W, neighbour).
[SiteAgent] Buildable area after setbacks: 6.00 x 12.50 m.
[StructureAgent] Stair bay: equal bays were too short for a dog-legged stair -> one row of bays made 4.43 m for the stair, the others 4.04 m.
[StructureAgent] Column grid 3 x 4 lines, bays 3.00 x 4.03/4.04/4.43 m, 12 columns, initial size 350 mm. Same grid on every floor (no floating columns).
[DaylightAgent] Every bay has an outside wall where windows are allowed.
[ProgramAgent] Mixed use: 1 shop(s) along the road, separate residential stair with its own door from the road. Floors above are residential.
[ProgramAgent] GROUND FLOOR: stair_F0, shop1_F0, toilet1_F0, store1_F0
[ProgramAgent] FIRST FLOOR: lobby1_F1, living1_F1, kitchen1_F1, dining1_F1, toilet1_F1, guest_bed1_F1, stair_F1
[ProgramAgent] SECOND FLOOR: master_bed1_F2, toilet1_F2, bed1_F2, toilet2_F2, lobby1_F2, family1_F2, stair_F2
[ProgramAgent] TERRACE FLOOR: puja1_F3, store1_F3, stair_F3
[LayoutAgent] 2 leftover bay(s) merged into living/dining/family spaces (open plan).
[LayoutAgent] Layout solved (optimal, objective 484). Stair bay (0, 0) on all floors.
[VastuAgent] Main door on S-facing road wall, toward E end (avoid SW).
[VastuAgent] Vastu: 15/18 rooms in a preferred zone.
[VastuAgent] INFO: Vastu: kitchen1_F1 is in NE zone (score -5). Accepted because code/daylight/structure rules come first.
[VastuAgent] INFO: Vastu: bed1_F2 is in NE zone (score -2). Accepted because code/daylight/structure rules come first.
[AccessAgent] 13 doors placed with clash-free swings; stair entered at its floor-level end on 3 floor(s) through an opening (no door onto the flights).
[AccessAgent] 1 unused passage bay(s) turned into shop godown / study / store rooms.
[AccessAgent] ERROR: toilet1_F0 (GROUND FLOOR) cannot be reached from the entrance.
[AccessAgent] ERROR: passage2_F0 (GROUND FLOOR) cannot be reached from the entrance.
[AccessAgent] 14 doors placed with clash-free swings; stair entered at its floor-level end on 3 floor(s) through an opening (no door onto the flights).
[DaylightAgent] WARNING: family1_F2: window 2.40 m wide is short of the 2.50 m target for a well-lit room.
[DaylightAgent] Placed 11 windows (20% of floor area target, plus extra windows on every other allowed outside wall) and 4 toilet ventilators; north/east walls preferred, west avoided.
[OutdoorAgent] Parking share: 85.0 m2 of open / setback land outside the right-of-way >= 20% of the plot (32.0 m2) OK.
[CodeCheckAgent] Ground coverage 47% (max 70%) OK.
[CodeCheckAgent] FAR 1.56 (max 1.75) OK. Built-up 250.4 m2.
[CodeCheckAgent] Light plane: 9.0 m <= 18.0 m OK.
[CodeCheckAgent] All bylaw / NBC 206 checks passed.
[StructureAgent] WARNING: 1 shop(s) with open shutters on the ground floor under walled floors = soft-storey risk. Keep the rear and side infill walls full height, avoid removing walls later, and run a proper NBC 105 analysis (ETABS / OpenSeesPy).
[StructureAgent] INFO: Stair core sits in a corner bay: if the stair walls are RCC, check torsional irregularity.
[StructureAgent] Frame check done (preliminary, not a substitute for analysis).
[CostAgent] Estimate: 2,695 sq ft built-up, premium finish, wooden ceiling -> NPR 218.5 lakh (incl. contingency).
[CostAgent] Over budget with premium + wooden ceiling. Best fit: standard finish + pvc ceiling = NPR 149.8 lakh.
[CostAgent] Within budget (NPR 150.0 lakh), margin NPR 0.2 lakh.
[Orchestrator] Door/route problem in this layout -> re-solving with another layout (seed 52) before changing the program.
===== design round 4 =====
[SiteAgent] Road on: bottom (S, 6.0 m). Plot is S-facing.
[SiteAgent] Plot 10.00 x 16.00 m = 160.0 m2 = 5.03 aana.
[SiteAgent] Building height ~9.0 m (3 floors + mumty) -> neighbour setback 2.0 m (mixed).
[SiteAgent] bottom main road 6.0 m (right-of-way 6.0 m): 1.5 m setback.
[SiteAgent] Windows allowed on: top (N, neighbour), right (E, neighbour), bottom (S, road), left (W, neighbour).
[SiteAgent] Buildable area after setbacks: 6.00 x 12.50 m.
[StructureAgent] Stair bay: equal bays were too short for a dog-legged stair -> one row of bays made 4.43 m for the stair, the others 4.04 m.
[StructureAgent] Column grid 3 x 4 lines, bays 3.00 x 4.03/4.04/4.43 m, 12 columns, initial size 350 mm. Same grid on every floor (no floating columns).
[DaylightAgent] Every bay has an outside wall where windows are allowed.
[ProgramAgent] Mixed use: 1 shop(s) along the road, separate residential stair with its own door from the road. Floors above are residential.
[ProgramAgent] GROUND FLOOR: stair_F0, shop1_F0, toilet1_F0, store1_F0
[ProgramAgent] FIRST FLOOR: lobby1_F1, living1_F1, kitchen1_F1, dining1_F1, toilet1_F1, guest_bed1_F1, stair_F1
[ProgramAgent] SECOND FLOOR: master_bed1_F2, toilet1_F2, bed1_F2, toilet2_F2, lobby1_F2, family1_F2, stair_F2
[ProgramAgent] TERRACE FLOOR: puja1_F3, store1_F3, stair_F3
[LayoutAgent] 3 leftover bay(s) merged into living/dining/family spaces (open plan).
[LayoutAgent] Layout solved (optimal, objective 484). Stair bay (0, 0) on all floors.
[VastuAgent] Main door on S-facing road wall, toward E end (avoid SW).
[VastuAgent] Vastu: 15/18 rooms in a preferred zone.
[VastuAgent] INFO: Vastu: kitchen1_F1 is in NE zone (score -5). Accepted because code/daylight/structure rules come first.
[VastuAgent] INFO: Vastu: bed1_F2 is in NE zone (score -2). Accepted because code/daylight/structure rules come first.
[AccessAgent] 13 doors placed with clash-free swings; stair entered at its floor-level end on 3 floor(s) through an opening (no door onto the flights).
[AccessAgent] 1 unused passage bay(s) turned into shop godown / study / store rooms.
[AccessAgent] 14 doors placed with clash-free swings; stair entered at its floor-level end on 3 floor(s) through an opening (no door onto the flights).
[DaylightAgent] WARNING: family1_F2: window 2.40 m wide is short of the 2.50 m target for a well-lit room.
[DaylightAgent] Placed 11 windows (20% of floor area target, plus extra windows on every other allowed outside wall) and 4 toilet ventilators; north/east walls preferred, west avoided.
[OutdoorAgent] Parking share: 85.0 m2 of open / setback land outside the right-of-way >= 20% of the plot (32.0 m2) OK.
[CodeCheckAgent] Ground coverage 47% (max 70%) OK.
[CodeCheckAgent] FAR 1.56 (max 1.75) OK. Built-up 250.4 m2.
[CodeCheckAgent] Light plane: 9.0 m <= 18.0 m OK.
[CodeCheckAgent] All bylaw / NBC 206 checks passed.
[StructureAgent] WARNING: 1 shop(s) with open shutters on the ground floor under walled floors = soft-storey risk. Keep the rear and side infill walls full height, avoid removing walls later, and run a proper NBC 105 analysis (ETABS / OpenSeesPy).
[StructureAgent] INFO: Stair core sits in a corner bay: if the stair walls are RCC, check torsional irregularity.
[StructureAgent] Frame check done (preliminary, not a substitute for analysis).
[CostAgent] Estimate: 2,695 sq ft built-up, premium finish, wooden ceiling -> NPR 218.5 lakh (incl. contingency).
[CostAgent] Over budget with premium + wooden ceiling. Best fit: standard finish + pvc ceiling = NPR 149.8 lakh.
[CostAgent] Within budget (NPR 150.0 lakh), margin NPR 0.2 lakh.
[Orchestrator] Design accepted in round 4.
```