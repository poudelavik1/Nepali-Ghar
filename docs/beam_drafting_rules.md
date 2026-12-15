# Beam layout and section drafting rules

The Butwal Block C reference ties together three views. The floor framing plan
locates the beam, the reinforcement elevation shows how the steel varies along
it, and the keyed cross-sections show the cage at specific cuts. Use this
sequence for residential drawing sets.

## Floor framing plan

Group related drawings on a titled sheet with an outer border and sheet
number. Place individual views in aligned panels with a clear heading and
space for dimensions and callouts. Keep beam sections, column sections and
storey-specific longitudinal details on separately labelled sheets.

1. Identify the floor and elevation. Use the same grid names and support
   locations as the architectural plans and structural model. Show grid
   dimensions, columns or walls, beam outlines and relevant slab openings.
2. Mark each beam or continuous beam run and list its width × overall depth
   in millimetres. Identify main beams and secondary beams from their actual
   support relationship. Show where secondary beams frame into main beams.
3. Use the same beam mark on the plan, longitudinal detail, cross-sections
   and beam schedule. Combine floors under one framing detail only when
   their geometry, supports, levels and reinforcement details match.
   Provide separate plan views for the top and bottom beam bars so their
   projected positions remain readable. List the bar counts, diameters and
   trial stirrup spacing by beam mark.
4. On each storey, use one beam size and one reinforcement schedule for all
   X-direction beams on the same grid line. Apply the same rule separately
   to Y-direction beams. Use the governing top, bottom and stirrup demands
   across all beams on the line. If a shared trial cannot meet the checks,
   flag the whole line for review. Reanalyse whenever a section size changes.

## Longitudinal reinforcement detail

Include a full-height reinforcement elevation for each X and Y grid line,
following the presentation in the supplied `agentfinalbce.dxf`. Show the
storey levels, columns, beam spans, support faces, section references and
stirrup zoning. Use `agentfinal.dxf` as the precedent for cross-section
linework and reinforcement callouts.

Show matching trial beam bars through interior beam-column joints and aligned
column bars through adjacent column segments. Label interior tension
development targets and show the measured horizontal anchorage at exterior
joints. At exterior terminations, show the inward L-hook and label its
required tail separately from the horizontal anchorage. Mark short joints
and identify the hook drawing as schematic until its bend and fit are checked.

1. Identify the beam mark, floor and grid line. Draw the full run with support
   faces and dimension the clear spans. Indicate any change in beam depth
   or level.
2. Show continuous top and bottom bars and any additional support or span
   bars as separate lines with separate quantities and diameters. Show
   cutoffs, anchorage and laps when the project detailing provides them.
3. Mark stirrup zones and dimension their extent from the support faces.
   Call out the stirrup diameter, leg count and centre-to-centre spacing
   for each verified zone.
4. Place keyed cut markers at the support and in the span wherever the
   reinforcement differs. Add cuts at changes in geometry or cage
   arrangement when a separate cross-section helps explain the detail.
   Show the matching beam cage beside the longitudinal detail. Label it as a
   trial envelope where the design results do not distinguish the stations.

## Cross-sections

1. Match every cut label to its location on the longitudinal detail. Show the
   width, depth, cover and slab relationship where confirmed. Draw
   longitudinal bars at their actual positions and group leader callouts
   by face, diameter and whether the bars are continuous or additional.
2. Draw the physical stirrup legs and any internal links or crossties in
   the project detail. Identify the arrangement and label the diameter,
   leg count and longitudinal spacing. Show side-face bars when the design
   provides them. Use the light outline style seen in `agentfinal.dxf`.
   Draw the steel edges with fine strokes and leave the space between them
   clear. Keep the rounded corners, inward hook tails and diameter callout.
   Use the same profile in the DXF and calculation report. Verify final bend
   and hook dimensions before making a fabrication schedule.
3. Use distinct layers or line weights for concrete, reinforcement,
   dimensions and annotations. Keep bar leaders and dimensions clear of
   the cage. Show the plotted scale or mark the view as schematic.

## Checks before issuing a drawing

- Trace each plan mark to its schedule and each cut marker to its matching
  section. Check dimensions, bar counts, diameters and stirrup callouts
  against the same project records.
- When the analysis supplies only member-wide envelopes, show an envelope
  section and label station-specific bars, cutoffs and stirrup zones as
  pending. Use the same longitudinal envelope bars at supports and midspan
  until station-level reinforcement and cutoffs are verified. For trial link
  spacing, use the full grid-line demand envelope and the spacing limits in
  [NBC 105:2025 Annex A 4.1.3](https://giwmscdnone.gov.np/media/files/NBC_105_2025_Seismic%20Design%20of%20Buildings%20in%20Nepal_lqqvx6a.pdf#page=86).
  Show end zones at least twice the effective depth from the support face,
  a first link within 50 mm and a middle limit of half the effective depth.
  Keep closer links where demand controls or torsion requires review.
- Use the Butwal drawing as a drafting precedent. Its member sizes, bar
  schedules and spacings belong to that project. Use the current
  project's analysis and approved detailing to populate the new sheets.

See [beam and column section detailing](rc_section_detailing.md) for the
generator's current reinforcement screens and their limits.
