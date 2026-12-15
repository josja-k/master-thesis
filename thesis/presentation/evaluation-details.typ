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
    table.cell(fill: fill, text(size: 18pt, weight: "bold",
      fill: if includes-zero { luma(45%) } else { black },
      [#format-percent(change, signed: true)#if includes-zero [#sym.dagger]],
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
    ..overview-data.ablations.map(run => header(run.label, size: 14pt)),
    ..components.map(((id, name)) => (
      row-label(name, size: 15pt),
      ..overview-data.ablations.map(run => cell(run, id)),
    )).flatten(),
  )
  v(4pt)
  note[Compared with unaligned MathHash, 432 bit, no extraction blur, power 0.75, Haar. #sym.dagger Not significant: the 95% bootstrap interval includes zero.]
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
#let hard-negative-overview(methods: ("math_hash", "vishash", "pdq", "phash", "dhash", "ahash"), examples: true) = {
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
  let results = [
      #set par(justify: false)
      #v(6pt)
      #table(
        columns: (1.9fr,) + (1fr,) * methods.len(),
        align: center + horizon,
        inset: (x: 2pt, y: 13pt),
        stroke: 2pt + white,
        table.cell(fill: white)[],
        ..methods.map(id => header(name(id), mathhash: id.starts-with("math_hash"), size: 12pt)),
        ..groups.map(((group, label)) => {
          let scores = methods.map(id => score(group, id))
          let best = calc.max(..scores)
          (
            row-label(label, size: 14pt),
            ..scores.map(value => table.cell(fill: shade.sample(calc.max(0, value - 0.2) / 0.8 * 100%),
              text(size: 17pt, weight: if value == best { "bold" } else { "regular" },
                fill: if value == best { mathhash-red } else { black },
                format-percent(value, digits: 0)))),
          )
        }).flatten(),
      )
      #v(4pt)
      #note[Strict win rate in percent: share of queries where the original ranks ahead of the edited copy. Ties count as losses. Best per row in bold.]
  ]
  if not examples { return results }
  grid(
    columns: (3.2fr, 1fr),
    column-gutter: 20pt,
    align: horizon,
    results,
    [
      #set text(size: 11pt)
      #set align(center)
      #image("../contents/results/assets/hard-negative-sine-original.png", height: 122pt)
      #v(-4pt)
      #align(center)[A: original]
      #image("../contents/results/assets/hard-negative-sine-axis-labels.png", height: 122pt)
      #v(-4pt)
      #align(center)[C: axis labels changed]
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
    pdq-table(("math", "flickr", "patents"), [Weighted PDQ scores on #split-phrase(pdq-data.runs). Differences from plain PDQ are in percentage points. #sym.dagger Not significant: the 95% bootstrap interval includes zero.], mark-zero: true),
  )
}

#let backup-weighting() = {
  set par(justify: false)
  show figure.caption: set text(size: 9pt)
  scale(150%, reflow: true, aggregation-sensitivity-table(flickr-catalog))
}

// Backup: the original maths test split against the alternate one built after freezing MathHash.
#let test-alt-data = json("../contents/results/assets/test_alt_comparison.json")
#let backup-test-alt() = {
  let ids = ("math_hash", "math_hash_256", "math_hash_blur", "math_hash_aligned", "vishash", "pdq", "phash", "dhash", "ahash")
  let algorithm(id) = test-alt-data.algorithms.find(a => a.id == id)
  let variants = (math_hash: [MathHash], math_hash_256: [MathHash, 256 bit], math_hash_blur: [MathHash, extraction blur], math_hash_aligned: [MathHash, aligned])
  let short(a) = variants.at(a.id, default: [#a.label])
  set par(justify: false)
  grid(
    columns: (1fr, 1.25fr), column-gutter: 24pt, align: top,
    {
      set text(size: 14pt)
      [*Why:* an ablation was accidentally run on the original test split, and partly informed removing alignment]
      v(6pt)
      [*New split:* 600 images from 14 unseen books (the old split: 6 books, 3 of them about 80%). Built after freezing MathHash, run once]
      v(6pt)
      [*Result:* base MathHash drops least, and not significantly. Its lead over VisHash shrinks from 3.35 to 2.36 points, still significant]
      v(6pt)
      [This suggests the images differ between the splits, rather than overfitting to the old one, but it cannot prove it]
    },
    {
      set text(size: 12pt)
      table(
        columns: (auto, 1fr, 1fr, 1fr), align: (x, y) => if x == 0 { left + horizon } else { center + horizon },
        inset: (x: 6pt, y: 4.5pt), stroke: none,
        fill: (x, y) => if y > 0 and calc.even(y) { luma(95%) },
        header[Weighted MRR], header[`test`], header[`test_alt`], header[Change],
        ..ids.map(id => {
          let a = algorithm(id)
          let m = a.metrics.MRR
          let significant = m.difference_ci_lower > 0 or m.difference_ci_upper < 0
          let change = format-percent(m.difference, signed: true)
          (
            if id.starts-with("math_hash") { text(fill: mathhash-red, weight: "bold", short(a)) } else { strong(short(a)) },
            format-percent(m.original), format-percent(m.test_alt),
            if significant { strong(change) } else { text(fill: luma(45%), change + sym.dagger) },
          )
        }).flatten(),
      )
      note[Change in percentage points. #sym.dagger Not significant: the 95% bootstrap interval includes zero.]
    },
  )
}

// Backup: the extraction-blur variant on the hard negatives, left out of the main slide.
// Pairwise differences come from the thesis's paired bootstrap (upper-triangular matrices per subgroup).
// a minus b from an upper-triangular pairwise matrix (row i holds i minus each later algorithm).
#let pairwise-difference(run, metric, a, b) = {
  let ids = run.algorithms.map(algorithm => if type(algorithm) == dictionary { algorithm.id } else { algorithm })
  let rows = run.metrics.at(metric)
  let (i, j) = (ids.position(id => id == a), ids.position(id => id == b))
  if i < j { rows.at(i).at(j - i - 1) } else {
    let cell = rows.at(j).at(i - j - 1)
    (estimate: -cell.estimate, ci_lower: -cell.ci_upper, ci_upper: -cell.ci_lower)
  }
}
#let hard-negative-difference(group, a, b) = pairwise-difference(
  hard-negative-data.pairwise.at(group), "Strict pairwise win rate", a, b,
)

#let backup-hard-negative-blur() = {
  let names = (math_hash: [MathHash], math_hash_blur: [MathHash + blur], vishash: [VisHash], pdq: [PDQ])
  let pairs = (
    ("math_hash_blur", "pdq"), ("math_hash", "pdq"), ("math_hash_blur", "math_hash"),
    ("math_hash", "vishash"), ("math_hash_blur", "vishash"), ("pdq", "vishash"),
  )
  let groups = (("All", [All edits]), ("Other content edits", [Without axis-label edits]))
  let cell(interval) = {
    let significant = interval.ci_lower > 0 or interval.ci_upper < 0
    let value = format-percent(interval.estimate, signed: true)
    let range = text(size: 9pt, fill: luma(40%))[[#format-percent(interval.ci_lower, signed: true), #format-percent(interval.ci_upper, signed: true)]]
    table.cell(fill: if not significant { white } else if interval.estimate > 0 { rgb("#e8eef3") } else { rgb("#f8dddd") })[
      #if significant { strong(value) } else { text(fill: luma(45%), value + sym.dagger) }       #range
    ]
  }
  set par(justify: false)
  grid(
    columns: (1fr, 1.15fr), column-gutter: 22pt, align: top,
    [
      #text(size: 13pt, weight: "bold")[Strict win rate]
      #hard-negative-overview(methods: ("math_hash", "math_hash_blur", "vishash", "pdq"), examples: false)
    ],
    [
      #text(size: 13pt, weight: "bold")[Differences: first minus second method]
      #v(6pt)
      #set text(size: 11pt)
      #table(
        columns: (auto, 1fr, 1fr), align: (x, y) => if x == 0 { left + horizon } else { center + horizon },
        inset: (x: 5pt, y: 3.5pt), stroke: 0.5pt + luma(85%),
        header([Pair (points)], size: 10pt), ..groups.map(((_, label)) => header(label, size: 10pt)),
        ..pairs.map(((a, b)) => (
          table.cell(align: left + horizon, strong[#names.at(a) #sym.minus #names.at(b)]),
          ..groups.map(((group, _)) => cell(hard-negative-difference(group, a, b))),
        )).flatten(),
      )
      #note[Brackets: 95% paired bootstrap interval. #sym.dagger Not significant: the interval includes zero.]
    ],
  )
  v(6pt)
  set text(size: 14pt)
  [- Without axis-label edits, only MathHash with blur is significantly ahead of PDQ; on axis-label edits, blur does worse than base MathHash (50% vs 54%)
  - Blur is not in the main talk, as it lowers retrieval performance on the benchmark]
}

// Backup: hash sizes, and how the 256-bit MathHash (PDQ's size) compares.
#let overview-runs = json("../contents/results/assets/overview_metrics.json").test
#let pairwise-runs = json("../contents/results/assets/pairwise_metrics.json").runs
#let backup-hash-sizes() = {
  let sizes = (
    ([MathHash], [432 bits], true),
    ([MathHash, 256 bit], [256 bits], true),
    ([PDQ], [256 bits], false),
    ([VisHash], [144 values from $-3$ to $3$], false),
    ([aHash, dHash, pHash], [64 bits], false),
  )
  let ids = ("math_hash", "math_hash_256", "vishash", "pdq")
  let names = (math_hash: [MathHash], math_hash_256: [MathHash, 256 bit], vishash: [VisHash], pdq: [PDQ])
  let datasets = (("math", [Figures]), ("patents", [Patents]), ("flickr", [Photos]))
  let mrr(dataset, id) = overview-runs.find(run => run.dataset == dataset).algorithms.find(a => a.id == id).metrics.MRR.weighted.estimate
  let best(dataset) = calc.max(..ids.map(id => mrr(dataset, id)))
  let gap-256-pdq(dataset) = pairwise-difference(
    pairwise-runs.find(run => run.dataset == dataset), "MRR", "math_hash_256", "pdq",
  )
  let name-cell(body, mathhash) = if mathhash { text(fill: mathhash-red, weight: "bold", body) } else { strong(body) }
  set par(justify: false)
  grid(
    columns: (1fr, 1.1fr), column-gutter: 24pt, align: top,
    {
      set text(size: 13pt)
      table(
        columns: (auto, 1fr), align: left + horizon,
        inset: (x: 6pt, y: 5pt), stroke: none,
        fill: (x, y) => if y > 0 and calc.even(y) { luma(95%) },
        header[Method], header[Hash],
        ..sizes.map(((name, size, mathhash)) => (name-cell(name, mathhash), size)).flatten(),
      )
    },
    {
      set text(size: 13pt)
      table(
        columns: (auto, 1fr, 1fr, 1fr), align: (x, y) => if x == 0 { left + horizon } else { center + horizon },
        inset: (x: 6pt, y: 5pt), stroke: none,
        fill: (x, y) => if y > 0 and calc.even(y) { luma(95%) },
        header[Weighted MRR], ..datasets.map(((_, name)) => header(name)),
        ..ids.map(id => (
          name-cell(names.at(id), id.starts-with("math_hash")),
          ..datasets.map(((key, _)) => {
            let value = mrr(key, id)
            let cell = format-percent(value)
            if value == best(key) { strong(cell) } else { cell }
          }),
        )).flatten(),
        table.hline(stroke: 0.8pt + luma(25%)),
        name-cell([256 bit #sym.minus PDQ], true),
        ..datasets.map(((key, _)) => {
          let d = gap-256-pdq(key)
          stack(spacing: 3pt,
            strong(format-percent(d.estimate, signed: true)),
            text(size: 9pt, fill: luma(35%))[[#format-percent(d.ci_lower), #format-percent(d.ci_upper)]],
          )
        }),
      )
      note[Figures: #raw("test_alt") split; patents and photos: #raw("test") split. Last row: percentage points, 95% paired bootstrap interval.]
    },
  )
  v(10pt)
  set text(size: 15pt)
  let gaps = datasets.map(((key, _)) => gap-256-pdq(key).estimate)
  [- 432 bits matches VisHash at 3 bits per value; 256 bits matches PDQ
  - At the same size as PDQ, MathHash (256) is still #format-percent(calc.min(..gaps), digits: 1) to #format-percent(calc.max(..gaps), digits: 1) points ahead of it, significant on every dataset
  - At 256 bits, MathHash loses 0.2 to 0.4 points and keeps its place against the other methods on every dataset
  - aHash, dHash and pHash are simple 64-bit baselines]
}

// Backup: detection with one global threshold vs ranking, on selected transformations.
#let math-catalog = json("../contents/results/assets/transformation_metrics.json").runs.math_test_alt
#let backup-detection() = {
  let rows = (
    ("5p_right_crop", [5% right crop]),
    ("10p_right_shift", [10% right shift]),
    ("vignette_0_7", [Vignette (0.7)]),
    ("line_erosion_1px", [Line erosion (1 px)]),
    ("downscaled_4x", [Downscaled 4$times$]),
  )
  let methods = (("math_hash", [MathHash]), ("vishash", [VisHash]), ("pdq", [PDQ]))
  let metrics = (("MRR", [MRR]), ("TPR@FPR=0.01", [TPR 1%]), ("TPR@FPR=0.001", [TPR 0.1%]))
  let value(transformation, id, metric) = {
    let index = math-catalog.algorithms.position(a => a.id == id)
    math-catalog.rows.find(row => row.transformation == transformation).metrics.at(metric).at(index)
  }
  set par(justify: false)
  set text(size: 15pt)
  [- *MRR:* is the original ranked near the top for this query?
  - *TPR at a fixed FPR:* with one distance threshold for all queries, chosen so 1% or 0.1% of non-matching pairs pass, how many true matches pass?]
  v(6pt)
  table(
    columns: (1.7fr,) + (1fr,) * (methods.len() * metrics.len()),
    align: center + horizon,
    inset: (x: 2pt, y: 6pt),
    stroke: 2pt + white,
    table.vline(x: 1 + metrics.len(), stroke: 10pt + white),
    table.vline(x: 1 + 2 * metrics.len(), stroke: 10pt + white),
    table.cell(fill: white, rowspan: 2)[],
    ..methods.map(((id, name)) => table.cell(colspan: metrics.len(),
      fill: if id == "math_hash" { mathhash-red } else { luma(15%) },
      text(size: 12pt, fill: white, weight: "bold", name))),
    ..methods.map(_ => metrics.map(((_, name)) => header(name, size: 10pt))).flatten(),
    ..rows.map(((transformation, name)) => (
      row-label(name, size: 11pt),
      ..methods.map(((id, _)) => metrics.map(((metric, _)) =>
        text(size: 12pt, format-percent(value(transformation, id, metric), digits: 1))
      )).flatten(),
    )).flatten(),
  )
  note[Mathematical figures, #raw("test_alt") split. Percentages. No significance tests on these individual numbers.]
  v(4pt)
  [- 5% right crop: MathHash is just ahead on MRR, but at 0.1% FPR PDQ detects 99.3% and MathHash 91.6%
  - Large collections need a very low FPR @morra_benchmarking_2019; we did not test MathHash at that scale]
}
