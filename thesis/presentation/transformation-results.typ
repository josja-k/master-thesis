#import "../contents/results/benchmark-table.typ": format-percent, category-marker, split-name

// Use the same maths snapshot as the thesis table (the test_alt split).
#let data = json("../contents/results/assets/transformation_metrics.json").runs.values().find(run => run.dataset == "math")
#let methods = ("math_hash", "vishash", "pdq")
#let indices = methods.map(id => range(data.algorithms.len()).find(i => data.algorithms.at(i).id == id))

#let transformation-results(highlight-inversion: false, highlight-best: false, highlight-shift: false, highlight-vignette: false) = {
  let rows = data.rows.filter(row => row.transformation != "original")
  let font-size = 9pt
  [
    #set block(spacing: 0pt)
    #set par(spacing: 0pt)
    #text(size: 15pt, weight: "bold")[Mathematical figures: MRR per transformation]
    #v(3pt)
    #text(size: 10pt, fill: luma(40%))[MRR in percent on the #split-name(data.split) split; the best score in each row is in bold.]
    #v(1pt)
    #grid(
      columns: (1fr, 1fr, 1.5fr, 1.3fr, 0.8fr),
      column-gutter: 3pt,
      ..("Geometric", "Photometric", "Filtering and distortion", "Resolution changes", "Overlays").map(category => [
        #category-marker(category)#h(2pt)#text(size: 8pt, category)
      ]),
    )
    #v(1pt)
    // Split after the last photometric row so that category stays in the left column.
    #let half = rows.len() - rows.rev().position(row => row.category == "Photometric")
    #let make-table(rows) = table(
      columns: (2.5fr,) + (1fr,) * indices.len(),
      align: (x, y) => if x == 0 { left + horizon } else { center + horizon },
      inset: (x: 3pt, y: 2pt),
      stroke: 1pt + white,
      table.cell(fill: luma(25%), text(size: font-size, fill: white, weight: "bold")[Transformation]),
      ..indices.map(i => table.cell(
        fill: if data.algorithms.at(i).id == "math_hash" { rgb("#8e0000") } else { luma(25%) },
        text(size: font-size, fill: white, weight: "bold", data.algorithms.at(i).label),
      )),
      ..rows.map(row => {
        let scores = row.metrics.MRR
        let best = calc.max(..indices.map(i => scores.at(i)).filter(v => v != none))
        let highlighted = (highlight-inversion and row.transformation == "full_colour_inversion") or (highlight-shift and row.transformation == "10p_right_shift") or (highlight-vignette and row.transformation in ("vignette_0_4", "vignette_0_7"))
        let row-size = if highlighted { 13pt } else { font-size }
        (
          table.cell(fill: if highlighted { rgb("#ffe66d") } else { luma(96%) })[
            #category-marker(row.category)#h(2pt)#text(size: row-size, row.transformation)
          ],
          ..indices.map(i => {
            let value = scores.at(i)
            table.cell(
              fill: if highlighted or (highlight-best and value == best) { rgb("#ffe66d") } else if data.algorithms.at(i).id == "math_hash" { rgb("#f8dddd") } else { rgb("#e8eef3") },
              text(size: row-size, weight: if value == best { "bold" } else { "regular" },
                if value == none { [--] } else { format-percent(value) }),
            )
          }),
        )
      }).flatten(),
    )
    #grid(
      columns: (1fr, 1fr), column-gutter: 14pt, align: top,
      make-table(rows.slice(0, half)),
      make-table(rows.slice(half)),
    )
  ]
}
