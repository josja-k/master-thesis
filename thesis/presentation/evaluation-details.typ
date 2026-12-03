#import "../contents/results/benchmark-table.typ": format-percent, split-phrase
#import "../contents/results/overview-tables.typ": data as overview-data, aggregation-sensitivity-table, validation-ablation-table, pdq-category-table
#import "../contents/results/summary-tables.typ": oracle-data, pdq-data, pdq-table

#let hard-negative-data = json("../contents/results/assets/hard_negative_metrics.json")
#let flickr-catalog = json("../contents/results/assets/transformation_metrics.json").runs.flickr_test

#let mathhash-red = rgb("#8e0000")
#let header(body, mathhash: false, size: 12pt) = table.cell(
  fill: if mathhash { mathhash-red } else { luma(25%) },
  text(size: size, fill: white, weight: "bold", body),
)
#let row-label(body, size: 13pt) = table.cell(
  fill: luma(25%), align: left + horizon,
  text(size: size, fill: white, weight: "bold", body),
)
#let note(body) = text(size: 10pt, fill: luma(35%), body)

// RQ3: change in weighted validation MRR when one component is changed.
#let ablation-overview() = {
  let components = (
    ("math_hash_no_blur_aligned", [Add foreground alignment]),
    ("math_hash_blur", [Add extraction blur]),
    ("math_hash_no_power", [AROP power 1 instead of 0.75]),
    ("math_hash_dct", [DCT instead of Haar]),
  )
  let cell(run, id) = {
    let variant = run.variants.find(variant => variant.id == id)
    // The data stores reference minus variant; show what the change does.
    let difference = variant.metrics.MRR.difference
    let change = -difference.estimate
    let includes-zero = difference.ci_lower <= 0 and difference.ci_upper >= 0
    let fill = if includes-zero { luma(94%) } else if change < 0 {
      rgb("#e79a9a").mix((white, 100% - calc.min(1, -change / 0.02) * 100%))
    } else { rgb("#cfe3cf") }
    table.cell(fill: fill, text(size: 15pt, weight: "bold",
      fill: if includes-zero { luma(45%) } else { black },
      [#format-percent(change, signed: true)#if includes-zero [†]],
    ))
  }
  set par(justify: false)
  text(size: 15pt, weight: "bold")[Change in weighted MRR on the validation sets (percentage points)]
  v(6pt)
  table(
    columns: (2.2fr, 1fr, 1fr, 1fr),
    align: center + horizon,
    inset: (x: 3pt, y: 12pt),
    stroke: 2pt + white,
    table.cell(fill: white)[],
    ..overview-data.ablations.map(run => header(run.label)),
    ..components.map(((id, name)) => (
      row-label(name),
      ..overview-data.ablations.map(run => cell(run, id)),
    )).flatten(),
  )
  v(4pt)
  note[Compared with unaligned MathHash, 432 bit, no extraction blur, power 0.75, Haar. † Not significant: the 95% bootstrap interval includes zero.]
}

// RQ4: per-image oracle against the best fixed choices.
#let oracle-overview() = {
  let row = oracle-data.rows.find(row => row.objective == "MRR" and row.metric == "MRR")
  let dataset-best = overview-data.test.map(run =>
    calc.max(..run.algorithms.map(algorithm => algorithm.metrics.MRR.weighted.estimate))
  )
  let per-dataset = dataset-best.sum() / dataset-best.len()
  set par(justify: false)
  table(
    columns: (auto, auto),
    align: (left + horizon, right + horizon),
    inset: (x: 14pt, y: 12pt),
    stroke: none,
    table.hline(stroke: 1pt),
    [*Choice of method*], [*Weighted MRR*],
    table.hline(stroke: 0.5pt),
    [One fixed method (MathHash)], format-percent(row.fixed),
    [Best method per dataset], format-percent(per-dataset),
    [Best method per image (oracle)], format-percent(row.oracle),
    table.hline(stroke: 1pt),
  )
  v(10pt)
  [Even a perfect per-image choice gains only *#format-percent(row.gain, signed: true) pp*.]
}

// Hard negatives: is the edited figure ranked below the true copy?
#let hard-negative-overview() = {
  let methods = ("math_hash", "math_hash_blur", "vishash", "pdq", "phash", "dhash", "ahash")
  let groups = (
    ("All edits", [All edits]),
    ("All except axis-label-only edits", [Without axis-label edits]),
    ("Axis-label edits only", [Axis-label edits only]),
  )
  let index(id) = hard-negative-data.algorithms.position(algorithm => algorithm.id == id)
  let score(group, id) = hard-negative-data.rows.find(row => row.label == group)
    .metrics.at("Strict pairwise win rate").at(index(id))
  let name(id) = {
    let algorithm = hard-negative-data.algorithms.at(index(id))
    if id == "math_hash_blur" [MathHash \ #text(size: 9pt)[with blur]] else { algorithm.label }
  }
  let shade = gradient.linear(rgb("#e79a9a"), rgb("#f4cccc"), rgb("#fcefef"), white)
  set par(justify: false)
  grid(
    columns: (3.2fr, 1fr),
    column-gutter: 20pt,
    align: horizon,
    [
      #v(6pt)
      #table(
        columns: (1.9fr,) + (1fr,) * methods.len(),
        align: center + horizon,
        inset: (x: 2pt, y: 11pt),
        stroke: 2pt + white,
        table.cell(fill: white)[],
        ..methods.map(id => header(name(id), mathhash: id.starts-with("math_hash"), size: 11pt)),
        ..groups.map(((group, label)) => {
          let scores = methods.map(id => score(group, id))
          let best = calc.max(..scores)
          (
            row-label(label, size: 12pt),
            ..scores.map(value => table.cell(fill: shade.sample(calc.max(0, value - 0.2) / 0.8 * 100%),
              text(size: 13pt, weight: if value == best { "bold" } else { "regular" },
                fill: if value == best { mathhash-red } else { black },
                format-percent(value, digits: 0)))),
          )
        }).flatten(),
      )
      #v(4pt)
      #note[Percentages of strict win rate. Best per row in bold.]
    ],
    [
      #set text(size: 11pt)
      #set align(center)
      #image("../contents/results/assets/hard-negative-sine-original.png", height: 122pt)
      #v(-4pt)
      #align(center)[Original]
      #image("../contents/results/assets/hard-negative-sine-axis-labels.png", height: 122pt)
      #v(-4pt)
      #align(center)[Axis labels changed]
    ],
  )
}

#let backup-ablations() = {
  set par(justify: false)
  set text(size: 10pt)
  show figure.caption: set text(size: 9pt)
  validation-ablation-table(mark-zero: true)
}

#let backup-pdq() = {
  set par(justify: false)
  set text(size: 11pt)
  show figure.caption: set text(size: 10pt)
  grid(
    columns: (1fr, 1fr),
    column-gutter: 20pt,
    align: horizon,
    pdq-category-table(),
    pdq-table(("math", "flickr", "patents"), [Weighted PDQ scores on #split-phrase(pdq-data.runs). Differences from plain PDQ are in percentage points. † Not significant: the 95% bootstrap interval includes zero.], mark-zero: true),
  )
}

#let backup-weighting() = {
  set par(justify: false)
  show figure.caption: set text(size: 9pt)
  scale(150%, reflow: true, aggregation-sensitivity-table(flickr-catalog))
}
