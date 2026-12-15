// Slide styling based on academic-conf-pre 0.1.0.
// LTeX: language=en-GB
#import "results-comparison.typ": results-comparison
#import "transformation-results.typ": transformation-results
#import "results-overview.typ": results-overview
#import "transformation-highlights.typ": hardest-transformations, per-image-type, inversion
#import "evaluation-details.typ": ablation-overview, oracle-overview, hard-negative-overview, backup-ablations, backup-pdq, backup-weighting, backup-test-alt, backup-hard-negative-blur, backup-hash-sizes, backup-detection
#let aspect-ratio = "16-9" // Also supports "4-3".
#let info = (
  title: [Perceptual hashing for mathematical figures],
  short-title: [Perceptual Hashing for Mathematical Figures],
  subtitle: [Algorithm design and evaluation method],
  author: "Josja Koopmans",
  email: none,
  date: datetime(day: 14, month: 12, year: 2026),
  institution: [Radboud University Nijmegen #sym.dot.c Internship at Dedicon],
  supervisors: (
    ([Daily Supervisor], [E. Schut, Dedicon]),
    ([Supervisor], [prof. dr. ir. A.P. de Vries]),
    ([Second reader], [prof. dr. ir. D. Hiemstra]),
  ),
)

#let primary = rgb("#c62828")
#let primary-dark = rgb("#8e0000")
#let side-margin = 55pt
#let display-date = info.date.display("[year]-[month]-[day]")
#set text(font: "Lato", size: 22pt, lang: "en")
#show raw: set text(font: "DejaVu Sans Mono")
#set document(title: info.title, author: info.author)
#set par(justify: true)
#set block(spacing: 0.8em)
#set list(marker: [\u{25e6}])
#show figure.caption: set text(size: 0.6em)
#show footnote.entry: set text(size: 0.6em)
#show figure.where(kind: table): set figure.caption(position: top)
#set cite(style: "chicago-author-date")
#show cite: set text(size: 0.65em, fill: luma(35%))

#let navigation = context {
  let sections = query(<presentation-section>)
  let current = sections.filter(section => section.location().page() <= here().page()).last(default: none)
  box(fill: black, width: 100%, height: 39.6pt, outset: (right: 2pt), align(center + horizon, {
    set text(size: 11pt)
    for section in sections {
      h(1em)
      link(section.location(), text(fill: if section == current { white } else { gray }, section.value))
    }
  }))
}

// Main slides show "n / N", with N the image credits slide. The backup index right after it is
// unnumbered, and the backup slides after that are lettered A, B, ...
// n is the physical page number: the page counter restarts at the backup index for the PDF page labels.
#let slide-label(n, total: true) = {
  let closing = query(<closing-slide>).first().location().page()
  if n == closing + 1 { none }
  else if n > closing + 1 { numbering("A", n - closing - 1) }
  else if total { str(n) + " / " + str(closing) }
  else { str(n) }
}

#let footer-height = 17pt
#let footer = box(fill: black, width: 100%, height: footer-height, outset: (bottom: 2pt, right: 2pt), align(horizon, {
  set text(size: 11pt, fill: white)
  grid(
    columns: (25%, 25%, 1fr, 5em),
    align: center,
    info.author,
    display-date,
    info.short-title,
    context slide-label(here().page()),
  )
}))

// Backup slides are listed on the backup index slide and link back to it.
// Marks the backup slide it is placed on as the first of a group on the backup index.
#let backup-group(name) = [#metadata(name) <backup-group>]

// page-numbering sets the PDF page label: "1" for main slides, "A" for backup slides, none for the index.
#let slide(title: none, section: none, backup: false, valign: horizon, page-numbering: "1", body) = {
  let title = if title == none { section } else { title }
  let title-bar = if backup {
    grid(
      columns: (1fr, auto), align: horizon,
      title,
      pad(right: 20pt, link(<backup-index>, text(size: 11pt, weight: "regular")[#sym.arrow.l Backup index])),
    )
  } else { title }
  page(
    "presentation-" + aspect-ratio,
    numbering: if backup { "A" } else { page-numbering },
    margin: (x: side-margin, top: 88pt, bottom: footer-height),
    header-ascent: 0pt,
    footer-descent: 0pt,
    header: align(top, pad(x: -side-margin, stack(
      navigation,
      if title != none {
        box(
          width: 100%,
          height: 39.6pt,
          outset: (right: 2pt),
          fill: gradient.linear(primary, black),
          inset: (left: 33pt),
          align(left + horizon, text(fill: white, weight: "bold", size: 1.3em, title-bar)),
        )
      },
    ))),
    footer: pad(x: -side-margin, footer),
    // background: place(center + horizon, dx: 75%, dy: 5%, image("figures/sydney.svg", width: 95%)),
  )[
    #if section != none [#metadata(section) <presentation-section>]
    #if backup [#metadata(title) <backup-slide>]
    #align(valign, block(width: 100%, breakable: false, body))
  ]
}

#let contents = context {
  for section in query(<presentation-section>) {
    block(spacing: 1.5em, text(fill: primary, weight: "bold", link(section.location(), section.value)))
  }
}

// A section marker is attached to its first slide for navigation.
#let deck(body, backup: false) = {
  let elements = if body.func() == [].func() { body.children } else { (body,) }
  let section = none
  let title = none
  let parts = ()

  for element in elements {
    if element.func() == heading and element.depth <= 2 {
      if title != none or parts.len() > 0 {
        slide(title: title, section: section, backup: backup, parts.join())
        section = none
        parts = ()
      }
      title = none
      if element.depth == 1 {
        section = element.body
      } else {
        title = element.body
      }
    } else if parts.len() > 0 or element not in ([ ], parbreak()) {
      parts.push(element)
    }
  }

  if title != none or parts.len() > 0 {
    slide(title: title, section: section, backup: backup, parts.join())
  }
}

#let composer(columns, ..bodies) = grid(
  columns: columns, column-gutter: 1em, align: horizon, ..bodies.pos(),
)

#let tblock(title: none, body) = grid(
  columns: 1,
  block(
    fill: primary-dark, width: 100%, radius: (top: 0.4em),
    inset: (top: 0.4em, bottom: 0.3em, x: 0.5em),
    text(fill: white, weight: "bold", title),
  ),
  rect(
    fill: gradient.linear(primary-dark, primary.lighten(90%), angle: 90deg),
    width: 100%, height: 4pt, stroke: none,
  ),
  block(
    fill: primary.lighten(90%), width: 100%, radius: (bottom: 0.4em),
    inset: (top: 0.4em, rest: 0.5em), body,
  ),
)

// Two examples in columns, with successive stages stacked within each column.
#let examples(top-label, bottom-label, math-top, math-bottom, photo-top, photo-bottom, borders: false) = {
  set text(size: 14pt)
  set par(justify: false)
  let example-image(path) = if borders {
    rect(stroke: 1.5pt + primary, inset: 1.5pt, image(path, height: 125pt))
  } else {
    image(path, height: 125pt, width: 100%, fit: "contain")
  }
  grid(
    columns: (1fr, 1fr), column-gutter: 24pt, row-gutter: 5pt,
    align(center, strong[Mathematical figure]),
    align(center, strong[Photograph]),
    align(center, example-image(math-top)),
    align(center, example-image(photo-top)),
    align(center, text(size: 12pt, top-label)),
    align(center, text(size: 12pt, top-label)),
    align(center, example-image(math-bottom)),
    align(center, example-image(photo-bottom)),
    align(center, text(size: 12pt, bottom-label)),
    align(center, text(size: 12pt, bottom-label)),
  )
}

// Background slides: the sine figure, a content-preserving edit, and a content-changing edit.
#let example-image(name) = rect(stroke: 0.5pt + luma(70%), inset: 2pt,
  image("figures/background/" + name, height: 150pt))

#let example-triplet(labels) = grid(
  columns: (1fr, 1fr, 1fr), column-gutter: 16pt, row-gutter: 6pt, align: center + top,
  ..("sine-original.png", "sine-transformed.png", "sine-axis-labels.png").map(example-image),
  ..labels,
)

// The opening slide's A, B and C again, now labelled with what a hash should do with each.
#let tradeoff-concept() = {
  set par(justify: false)
  let label(letter, verdict, property) = [*#letter: #verdict* \ #text(size: 15pt, fill: luma(35%), property)]
  example-triplet((
    [*A: original*], label[B][should match][Robustness], label[C][should not match][Discriminative power],
  ))
}

// The original on the left; the two edits as column headers, with % match per algorithm below.
// The edited copy should score high (robustness), the changed figure low (discriminative power).
// A changed-figure score is red when it is at least the preserved score: the wrong order.
#let tradeoff-table(rows, original-height: 210pt, edit-height: 140pt) = {
  set text(size: 15pt)
  set par(justify: false)
  let edit(name) = rect(stroke: 0.5pt + luma(70%), inset: 2pt, image("figures/background/" + name, height: edit-height))
  let caption(title, note) = [*#title* \ #text(size: 11pt, fill: luma(35%), note)]
  table(
    columns: (auto, auto, 1fr, 1fr), align: center + horizon, inset: (x: 8pt, y: 5pt),
    stroke: none, column-gutter: (14pt, 4pt, 4pt), row-gutter: (4pt, 8pt) + (3pt,) * rows.len(),
    fill: (x, y) => if x >= 2 and y >= 2 { luma(93%) },
    table.cell(rowspan: rows.len() + 2, stack(spacing: 6pt,
      rect(stroke: 0.5pt + luma(70%), inset: 2pt, image("figures/background/sine-original.png", height: original-height)),
      strong[Original])),
    [], edit("sine-transformed.png"), edit("sine-axis-labels.png"),
    [], caption[Content preserved][Robustness: should be high],
    caption[Axis labels changed][Discrimination: should be low],
    ..rows.map(((name, same, different)) => (
      table.cell(align: right, strong(name)),
      [#same%],
      if different >= same { text(fill: primary, weight: "bold")[#different%] } else [#different%],
    )).flatten(),
  )
}

// Two bit strings, with the differing bits highlighted and counted.
#let hamming-example(a, b) = {
  set text(size: 24pt)
  let differs = range(a.len()).map(i => a.at(i) != b.at(i))
  let row(bits) = range(bits.len()).map(i =>
    text(fill: if differs.at(i) { primary } else { black }, weight: if differs.at(i) { "bold" } else { "regular" }, raw(bits.at(i))))
  grid(
    columns: a.len() + 1, column-gutter: 6pt, row-gutter: 4pt, align: center,
    ..row(a), [],
    ..row(b), text(size: 20pt)[$arrow$ distance #differs.filter(d => d).len()],
  )
}

// The hard-negative test: does the transformed query land closer to the original than to the edited copy?
// The zoom shows the y-axis label, the only difference between the two references.
#let hard-negative-setup() = {
  set text(size: 11pt)
  set par(justify: false)
  set align(center)
  let path(name) = "figures/background/" + name
  let thumb(name, height) = rect(stroke: 0.5pt + luma(70%), inset: 2pt, image(path(name), height: height))
  // Enlarged y-axis label, made by generate_background_figures.py.
  let zoom(name) = rect(stroke: 0.75pt + primary, inset: 0pt, image(path(name.replace(".png", "-label.png")), height: 26pt))
  let reference(name, label) = stack(spacing: 5pt, thumb(name, 60pt), zoom(name), label)
  stack(spacing: 7pt,
    thumb("sine-transformed.png", 60pt),
    strong[Query: transformed original],
    text(size: 14pt)[$arrow.b$ closer to?],
    grid(columns: 2, column-gutter: 8pt,
      reference("sine-original.png", strong[Original]),
      reference("sine-axis-labels.png", strong[Edited copy]),
    ),
  )
}

// Haar signs as comparisons: the input values at the top, each box below the average of the two above it.
// Under every pair: is the left block brighter than the right? Same bits as the Haar signs.
#let haar-comparisons() = {
  let levels = ((9, 5, 2, 8, 7, 3, 1, 5), (7, 5, 5, 3), (6, 4))
  let block(value, span) = grid.cell(colspan: span, rect(
    width: 100%, height: 24pt, radius: 3pt, stroke: none, fill: luma(10% + value * 9%),
    align(center + horizon, text(size: 15pt, weight: "bold", fill: if value < 5 { white } else { black }, str(value))),
  ))
  let compare(a, b, span) = grid.cell(colspan: 2 * span, align(center, text(size: 13pt)[
    #a #if a > b [$>$] else [$<$] #b #sym.arrow #text(fill: primary, weight: "bold", if a > b { "1" } else { "0" })
  ]))
  grid(
    columns: (1fr,) * 8, column-gutter: 4pt, row-gutter: (3pt, 9pt),
    align: horizon,
    ..levels.map(values => {
      let span = int(8 / values.len())
      (
        ..values.map(value => block(value, span)),
        ..range(0, values.len(), step: 2).map(i => compare(values.at(i), values.at(i + 1), span)),
      )
    }).flatten(),
  )
}

// One 1D Haar pattern, as in math_hash._haar_basis without the scaling: 1, -1 or 0 per position.
// Index 0 is the average; index k >= 1 compares the halves of block k - 2^(level - 1) at that level.
#let haar-row(size, k) = {
  if k == 0 { return (1,) * size }
  let blocks = 1
  while blocks * 2 <= k { blocks *= 2 }
  let width = int(size / blocks)
  let start = (k - blocks) * width
  range(size).map(i => if i < start or i >= start + width { 0 } else if i < start + width / 2 { 1 } else { -1 })
}

// A 3D Haar pattern drawn on the AROP regions (orientation averaged): + and − regions.
// As in math_hash._spatial_bins: slice k covers 45k to 45(k + 1) degrees clockwise from the right
// (image y points down), so slices 0-3 are the bottom half. Rings are numbered from the centre.
#let haar-fill(sign) = if sign > 0 { rgb("#e79a9a") } else if sign < 0 { luma(30%) } else { luma(94%) }

#let haar-disc-shape(angle, radius, size: 100pt) = {
  let a = haar-row(8, angle)
  let r = haar-row(4, radius)
  let c = size / 2
  let point(rho, theta) = (c + rho * calc.cos(theta), c + rho * calc.sin(theta))
  let steps = 8
  let stroke = if size < 60pt { 0.4pt + white } else { 0.75pt + white }
  let sector(slice, ring) = {
    let (inner, outer) = (ring * c / 4, (ring + 1) * c / 4)
    let angles = range(steps + 1).map(s => (slice + s / steps) * 45deg)
    polygon(fill: haar-fill(a.at(slice) * r.at(ring)), stroke: stroke,
      ..angles.map(t => point(outer, t)), ..angles.rev().map(t => point(inner, t)))
  }
  box(width: size, height: size, for slice in range(8) { for ring in range(4) { place(sector(slice, ring)) } })
}

#let haar-disc(angle, radius, caption, size: 100pt) = stack(spacing: 6pt,
  haar-disc-shape(angle, radius, size: size),
  text(size: 11pt, caption),
)

// A 1D Haar pattern over the 8 orientation bins (0 to 180 degrees), as a strip of cells.
#let haar-strip(k, width: 44pt) = box(grid(columns: 8, column-gutter: 0.6pt,
  ..haar-row(8, k).map(sign => rect(width: (width - 4.2pt) / 8, height: 12pt, stroke: none, fill: haar-fill(sign)))))

// The options per axis, grouped by scale, and one combination of them.
#let haar-generation() = {
  set par(justify: false)
  set align(center)
  let mini = 34pt
  let scale(name, level) = box(text(size: 10pt, fill: luma(30%))[#name~#text(fill: primary, weight: "bold", str(level))])
  let axis(name, count) = align(right + horizon, text(size: 12pt)[*#name* \ #text(fill: luma(35%), count)])
  let cell(body) = align(center + horizon, body)
  let pad-to-8(items) = items + ([],) * (8 - items.len())
  let times = text(size: 16pt, sym.times)
  stack(spacing: 12pt,
    grid(
      columns: (auto,) + (mini + 10pt,) * 8, column-gutter: 3pt, row-gutter: 7pt, align: center + bottom,
      [],
      grid.cell(scale([average], 0)), grid.cell(scale([halves], 1)),
      grid.cell(colspan: 2, scale([quarters], 2)), grid.cell(colspan: 4, scale([eighths], 3)),
      axis([Slice], [8 options]), ..range(8).map(k => cell(haar-disc-shape(k, 0, size: mini))),
      axis([Ring], [4 options]), ..pad-to-8(range(4).map(k => cell(haar-disc-shape(0, k, size: mini)))),
      axis([Orientation], [8 options \ 0--180#sym.degree]), ..range(8).map(k => cell(haar-strip(k, width: mini + 6pt))),
    ),
    grid(
      columns: 7, column-gutter: 8pt, align: center + horizon,
      haar-disc-shape(1, 0, size: mini), times, haar-disc-shape(0, 1, size: mini), times, haar-strip(0, width: mini + 4pt),
      text(size: 16pt, sym.eq), haar-disc-shape(1, 1, size: 62pt),
    ),
  )
}

#let haar-3d-examples() = {
  set par(justify: false)
  set align(center)
  let legend(color, body) = box[#box(width: 9pt, height: 9pt, fill: color, baseline: 1pt) #body]
  stack(spacing: 8pt,
    grid(columns: (130pt,) * 4, column-gutter: 14pt, align: center + top,
      haar-disc(1, 0)[More pixels in the bottom \ half than the top?],
      haar-disc(0, 1)[More pixels near the \ centre than the edge?],
      haar-disc(1, 1)[Is the centre-vs-edge \ difference bigger at \ the bottom than the top?],
      haar-disc(2, 0)[Within the bottom half: \ more pixels on the right?],
    ),
    text(size: 11pt, fill: luma(30%))[
      The 8 slices #sym.times 4 rings from AROP. All orientations added together \
      #legend(rgb("#e79a9a"))[\+ regions] #h(10pt) #legend(luma(30%))[− regions] #h(10pt) #legend(luma(94%))[not used]
    ],
  )
}

// The retrieval task as a pipeline: the query and the references are hashed, compared by
// Hamming distance, and the rank of the original gives the score for this query.
#let retrieval-diagram() = {
  set par(justify: false)
  set text(size: 12pt)
  let path(name) = "figures/background/" + name
  let thumb(name, height: 70pt) = rect(stroke: 0.5pt + luma(70%), inset: 2pt, fill: white, image(path(name), height: height))
  let other(width: 98pt, height: 70pt) = rect(width: width, height: height, fill: luma(92%), stroke: 0.5pt + luma(70%),
    align(center + horizon, text(size: 10pt, fill: luma(40%))[other figure]))
  let caption(body) = text(size: 12pt, weight: "bold", body)
  let step(label) = stack(spacing: 3pt, text(size: 11pt, fill: primary, weight: "bold", label), text(size: 20pt, sym.arrow.r))
  let bits(body) = rect(fill: luma(95%), stroke: 0.5pt + luma(70%), radius: 3pt, inset: 6pt, text(size: 11pt, raw(body)))
  // A pile of cards, the front one last.
  let pile(cards, dx: 6pt, dy: 6pt, width: 0pt, height: 0pt) = box(
    width: width + dx * (cards.len() - 1), height: height + dy * (cards.len() - 1),
    for (i, card) in cards.enumerate() { place(dx: dx * (cards.len() - 1 - i), dy: dy * i, card) })
  let rank(n, body, note: none) = (
    text(size: 13pt, weight: "bold", fill: luma(35%), [\##n]), body,
    if note == none [] else { text(size: 12pt, fill: primary, weight: "bold", note) },
  )
  grid(
    columns: 8, column-gutter: 10pt, row-gutter: 28pt, align: center + horizon,
    // Query row.
    stack(spacing: 6pt, thumb("sine-original.png"), caption[Original]),
    step[transform],
    stack(spacing: 6pt, thumb("sine-transformed.png"), caption[Query]),
    step[hash],
    bits("1011 0100\n1110 0010\n..."),
    grid.cell(rowspan: 2, rect(width: 12pt, height: 150pt, stroke: (top: 1.5pt, right: 1.5pt, bottom: 1.5pt))),
    grid.cell(rowspan: 2, step[compare: \ Hamming \ distance]),
    grid.cell(rowspan: 2, stack(spacing: 10pt,
      caption[Ranked by distance],
      grid(
        columns: 3, column-gutter: 8pt, row-gutter: 5pt, align: left + horizon,
        ..rank(1, other(width: 70pt, height: 42pt)),
        ..rank(2, thumb("sine-original.png", height: 42pt), note: [original]),
        ..rank(3, other(width: 70pt, height: 42pt)),
        [], text(size: 11pt, fill: luma(40%))[... 600], [],
      ),
      text(size: 12pt)[Score: #text(fill: primary, weight: "bold")[1/2]],
    )),
    // Reference row.
    grid.cell(colspan: 3, stack(spacing: 6pt,
      pile((other(), thumb("sine-axis-labels.png"), thumb("sine-original.png")), width: 102pt, height: 74pt),
      caption[600 references, including the original])),
    step[hash],
    pile((bits("0110 1101\n..."), bits("1001 0011\n..."), bits("1011 0110\n...")), width: 82pt, height: 42pt),
  )
}

// aHash stages for a figure and a photograph, one row each.
#let ahash-stages() = {
  set text(size: 12pt)
  let cell(name, stage) = image("figures/background/" + name + "-ahash-" + stage + ".png", height: 95pt, width: 100%, fit: "contain")
  grid(
    columns: (auto, 1fr, 1fr, 1fr), column-gutter: 12pt, row-gutter: 5pt, align: center + horizon,
    [], strong[Greyscale], strong[Shrink to $8 times 8$], strong[Brighter than mean?],
    strong[Figure], cell("maths", "grey"), cell("maths", "small"), cell("maths", "bits"),
    strong[Photo], cell("photograph", "grey"), cell("photograph", "small"), cell("photograph", "bits"),
  )
}

#slide()[
  #set align(center)
  #set par(justify: false)
  #block(fill: primary, inset: 1.5em, radius: 0.5em, width: 100%)[
    #set text(fill: white, weight: "bold")
    #text(size: 1.2em, info.title)

    #info.subtitle
  ]
  #info.author

  #if info.email != none {
    text(size: 0.9em, info.email)
    parbreak()
  }

  #text(size: 0.6em, grid(
    columns: 2, column-gutter: 0.8em, row-gutter: 0.5em, align: (right, left),
    ..info.supervisors.map(((role, name)) => (text(fill: luma(35%), role), name)).flatten(),
  ))
]

// #slide(title: [Table of Contents])[
//   #contents
// ]

#let closing-slide = [
#slide()[
  #set align(center)
  #block(fill: primary, inset: (x: 3em, y: 0.7em), radius: 0.5em)[
    #text(size: 1.5em, fill: white, weight: "bold")[Thank you for your time]
  ]
  Any questions?
]

#slide(title: [References])[
  #set text(size: 9pt)
  #set par(justify: false)
  #show: columns.with(2, gutter: 16pt)
  #bibliography("../bibliography.bib", title: none, style: "chicago-author-date")
]

#slide(title: [Image credits])[
  #metadata(none) <closing-slide>
  #set text(size: 13pt)
  #set par(justify: false, hanging-indent: 1em, spacing: 0.9em)

  *Graph figure* (MathHash steps, AROP, aHash and datasets slides): Figure 5.15 from #link("https://appliedcombinatorics.org/book/s_graphs_eulerham.html#fig_graphs_eulerexample")[_Applied Combinatorics_], 2017.3 edition. #sym.copyright 2006--2025 Mitchel T. Keller and William T. Trotter, #link("https://creativecommons.org/licenses/by-sa/4.0/")[CC BY-SA 4.0]. Derived images are also under CC BY-SA 4.0.

  *Photograph* (MathHash steps, aHash and datasets slides): "Portland Head Light in Snow" by Brent Danley, from MIRFLICKR-25K, #link("https://creativecommons.org/licenses/by-nc-sa/2.0/")[CC BY-NC-SA 2.0]. Derived images are also under CC BY-NC-SA 2.0.

  *Patent drawing* (datasets slide): US Design Patent D873,534, Fig. 6, granted 28 January 2020. USPTO bulk data.

  *Eroded figure* (thin lines backup slide): from #link("https://math.libretexts.org/Bookshelves/Geometry/Euclidean_Plane_and_its_Relatives_(Petrunin)/16%3A_Spherical_geometry/16.05%3A_Section_5-")[_Euclidean Plane and Its Relatives_]. #sym.copyright Anton Petrunin, #link("https://creativecommons.org/licenses/by-sa/4.0/")[CC BY-SA 4.0]. The eroded version is also under CC BY-SA 4.0.

  *Sine figures* and *diagrams*: own work.
]

#slide(title: [Backup slides], valign: top, page-numbering: none)[
  #metadata(none) <backup-index>
  // Restart the count so the first backup slide gets PDF page label A.
  #counter(page).update(0)
  #context {
    set text(size: 15pt)
    set par(justify: false)
    // One row per group heading or slide. A slide that opens a group carries a backup-group marker.
    let rows = ()
    for entry in query(<backup-slide>) {
      let group = query(<backup-group>).find(g => g.location().page() == entry.location().page())
      if group != none {
        rows.push((kind: "group", cells: text(size: 12pt, fill: primary, weight: "bold", upper(group.value))))
      }
      let page = slide-label(entry.location().page(), total: false)
      rows.push((kind: "slide", cells: (
        link(entry.location(), text(fill: luma(45%), page)),
        link(entry.location(), entry.value),
      )))
    }
    // Two columns, filled top to bottom, split at the group heading closest to the middle.
    let starts = range(1, rows.len()).filter(i => rows.at(i).kind == "group")
    let half = starts.sorted(key: i => calc.abs(2 * i - rows.len())).first()
    let column(items) = grid(
      columns: (auto, 1fr), column-gutter: 0.8em, row-gutter: 0.45em,
      // Space above each group heading, except at the top of a column.
      ..items.enumerate().map(((i, row)) => if row.kind == "group" {
        grid.cell(colspan: 2, inset: (top: if i > 0 { 0.5em } else { 0pt }), row.cells)
      } else { row.cells }).flatten(),
    )
    grid(
      columns: (1fr, 1fr), column-gutter: 2em,
      column(rows.slice(0, half)), column(rows.slice(half)),
    )
  }
]

#deck(backup: true, [
== Example: aHash
#backup-group[Background]

#ahash-stages()

#block[
#set text(size: 16pt)
aHash steps visualized @krawetz_looks_2011.
]

== MathHash parameters
#backup-group[MathHash]

#block[
#set par(justify: false)
#set text(size: 13pt)
#table(
  columns: (auto, 1fr), align: (left + horizon, left + horizon),
  inset: (x: 8pt, y: 5pt), stroke: none,
  fill: (x, y) => if y == 0 { luma(25%) } else if calc.even(y) { luma(95%) },
  text(fill: white, weight: "bold")[Step], text(fill: white, weight: "bold")[Parameters],
  [*1. Foreground*], [Greyscale, at most 4096 px per side; foreground = at or below the Otsu threshold],
  [*2. Normalise*], [Fit into $256 times 256$, keep aspect ratio, centre on white. _Aligned variant:_ first crop to the 0.5--99.5th percentile of foreground pixels, plus a 3% margin],
  [*3. Structure, details*], [Structure: Canny edges, thresholds 50 and 150. Details: intensity below 205, drop components under 4 px, Otsu fallback if empty. _Blur variant:_ $5 times 5$ Gaussian blur first],
  [*4. AROP*], [8 angular $times$ 4 radial $times$ 8 orientation bins = 256 values per mask; structure-tensor orientations; 16 px padding; values raised to the power 0.75],
  [*5. Hash*], [Mean-centre, 3D Haar transform, sign of the $K = 216$ coarsest coefficients per mask (constant excluded): 432 bits, the size of VisHash's 144 values at 3 bits. _256-bit variant:_ $K = 128$, the size of PDQ],
  [*Compare*], [Hamming distance],
)
#v(4pt)
#text(size: 10pt, fill: luma(35%))[Canny thresholds, detail threshold, minimum component size and blur kernel are fixed heuristics from informal validation experiments, not optimised.]
]

== Haar transform in 1D

The same questions on a single list of numbers

#block[
#set text(size: 15pt)
#set par(justify: false)

#v(4pt)
#pad(x: 60pt, haar-comparisons())
#v(4pt)

- Each bit: is the left block brighter than the right? Each box is the average of the two above it
- Read coarse to fine: #h(4pt) *1 | 1 1 | 1 0 1 0*
- MathHash asks these questions along all three AROP axes: slices, rings and orientations
]

== Generating the questions

Pick one option per axis and combine them

#grid(
  columns: (1.75fr, 1fr), column-gutter: 20pt, align: horizon,
  haar-generation(),
  block[
    #set text(size: 15pt)
    #set par(justify: false)
    - Multiply signs: dark #sym.times dark = pink. Unused stays unused
    - Example: bottom vs top #sym.times centre vs edge #sym.times all orientations
    - 8 #sym.times 4 #sym.times 8 = 256. Drop all-average: 255 questions
    - Broadness = sum of red numbers (here 1 + 1 + 0 = 2). Keep the 216 lowest
  ],
)

== Hash sizes: is the comparison fair?
#backup-hash-sizes()

== Runtime

#block[
#set par(justify: false)
- *Hashing* 
  - Milliseconds per image for every method
  - Very rough timings suggest MathHash is faster than VisHash and PDQ on figures and patents. Not a controlled measurement, do not rely on it
- *Comparing*
  - Binary hashes (all included here except VisHash): Hamming distance
  - VisHash: Euclidean distance over 144 values, a bit more work
]

== Re-done maths test split
#backup-group[Benchmark]
#backup-test-alt()

== Detection: TPR at a fixed FPR
#backup-detection()

== Sensitivity to weighting, photographs
#backup-weighting()

== MRR per transformation, mathematical figures
#backup-group[Results]
#transformation-results()

== Pairwise MRR differences, mathematical figures
#results-comparison(primary-dark)

== Pairwise Recall\@5 differences, mathematical figures
#results-comparison(primary-dark, metric: "Recall@5")

== Pairwise MRR differences, photographs
#results-comparison(primary-dark, dataset: "flickr")

== Full colour inversion
Only MathHash survives colour inversion; every other hash drops to about 0%
#per-image-type(rows: inversion, digits: 2)

== Thin lines under erosion

#align(center, image("figures/datasets/erosion-example.png", height: 130pt))

#block[
#set text(size: 15pt)
#set par(justify: false)
- 1-pixel line erosion: MathHash MRR 92.61% on #raw("test"), 81.31% on #raw("test_alt"). PDQ: 99.20%
- Mostly one book, _Euclidean Plane and Its Relatives_ (79 images), with lines about 1 px wide
- Erosion removes nearly all lines, leaving part of the labels
- On that book: MathHash 25.7%, VisHash 77.8%, PDQ 100%. Other books: MathHash 75.1--100%
- Performance depends on the exact input: evaluate on the data you will use
]

== Ablation study
#backup-group[Ablations and alignment]

Alignment and extraction blur hurt on every dataset

#text(size: 14pt, fill: luma(30%))[*Alignment:* crop to the foreground before normalising #h(1em) *Extraction blur:* $5 times 5$ Gaussian blur before step 3]
#ablation-overview()

== All ablations
#backup-ablations()

== Aligned PDQ variants
#backup-pdq()

== Content-adaptive hashing
#backup-group[Content-adaptive hashing]

What if we picked a different hash based on the image?

#oracle-overview()

== Trade-off example: MathHash
#backup-group[Hard negatives]
#tradeoff-table((
  ([aHash], 94, 100),
  ([PDQ], 59, 93),
  ([VisHash], 88, 96),
  ([MathHash], 76, 99),
), original-height: 115pt, edit-height: 68pt)

#block[
#set text(size: 13pt)
#set par(justify: false)
- Preserved copy: scaled to 90%, shifted, faded, and saved as JPEG at quality 15
- Changed: only the axis labels, $x, y$ $arrow$ $u, g(u)$, from the hard-negative set
- MathHash makes the same mistake: only 4 of its 432 bits change with the new labels
- Axis-label-only edits, transformed queries: the original wins in aHash 23%, PDQ 77%, VisHash 61%, MathHash 54% of trials
- All other edits: aHash 75%, PDQ 92%, VisHash 90%, MathHash 94%
]

== Hard negatives: Detailed
#backup-hard-negative-blur()

== Answers to the research questions
#backup-group[Conclusion]

#block[
#set par(justify: false)
*MathHash on figures:* best at retrieving transformed figures, with 97.11% MRR, 2.36 points ahead of VisHash. On photos, VisHash leads.

#v(14pt)
#set text(size: 17pt)
#let topic(name) = text(fill: primary, weight: "bold", name)
#grid(
  columns: (auto, auto, 1fr), column-gutter: 12pt, row-gutter: 16pt, align: left + top,
  strong[RQ1], topic[Benchmark], [Per-transformation scores reveal trade-offs that aggregates hide],
  strong[RQ2], topic[Hardest transformations], [Shifts and vignettes; vignette breaks VisHash only on drawings],
  strong[RQ3], topic[Design choices], [Help some transformations and hurt others, e.g. alignment],
  strong[RQ4], topic[Per-image selection], [Up to 1.36 MRR points better; practical gain unknown],
)
]
])

]

// Below, = names a section and == starts a slide.
#show: body => deck(body) + closing-slide

= Background
== How similar are these images?

#example-triplet((
  [*A*], [*B*], [*C*],
))

#align(center)[Which images show the same figure?]

== Perceptual hashing

#grid(
  columns: (1fr, auto, 1.4fr), column-gutter: 20pt, align: center + horizon,
  image("figures/background/sine-original.png", height: 120pt),
  text(size: 1.5em, sym.arrow.r),
  text(size: 18pt, raw("1011 0100 1110 0010 ...")),
)

#v(10pt)
Compare two hashes with the *Hamming distance*: the number of bits that differ

#align(center, hamming-example("10110100", "10010110"))

- Near-duplicate $arrow$ small distance
- Different image $arrow$ large distance

== Robustness vs discriminative power

#tradeoff-concept()

== Perceptual hashing at Dedicon

Dedicon is a foundation that makes works accessible for people who are visually impaired or have reading disabilities.

- Use perceptual hashing for deduplication
- Images taken from textbooks with screenshots
- Turned into text descriptions, tactile versions, etc.
- Duplicate images cause duplicate work

Goal: Detect these duplicates

== Existing hashes

#block[
#set par(justify: false)
- *aHash*, *dHash*, *pHash* @krawetz_looks_2011
- *PDQ* @dalins_pdq_2019
\
Closest prior work: *VisHash* @oyen_vishash_2021, designed for diagrams, but produces a vector, not a binary hash
]

== What existing evaluations are missing

#block[
#set par(justify: false)
- Only aggregate scores, which hide _which_ transformations fail @biloshchytska_multilevel_2026 \
  #text(fill: primary)[$arrow$ Results per transformation]
- Random negatives are too easy @zhou_when_2023 @biloshchytska_multilevel_2026 \
  #text(fill: primary)[$arrow$ Hard negatives with small content edits]
- Each paper uses its own dataset @biloshchytska_multilevel_2026 \
  #text(fill: primary)[$arrow$ Three public, reproducible, datasets, including one for mathematical figures]
]

== Research questions

#block[
#set par(justify: false)
*RQ:* How effectively can a perceptual hashing algorithm designed for mathematical figures retrieve the originals from transformed queries?

#v(20pt)
#let topic(n, name) = box(width: 100%, fill: primary.lighten(90%), radius: 0.4em, inset: (x: 14pt, y: 14pt),
  stack(dir: ltr, spacing: 14pt,
    text(size: 18pt, weight: "bold", fill: primary)[RQ#n],
    text(size: 18pt, weight: "bold", name)))
#grid(
  columns: (1fr, 1fr), column-gutter: 18pt, row-gutter: 14pt,
  topic(1)[Benchmark], topic(2)[Hardest transformations],
  topic(3)[Design choices], topic(4)[Per-image selection],
)
]

= MathHash
== MathHash

New method: *MathHash*

1. Determine the foreground
2. Normalise
3. Separate structure and detail components
4. Generate a vector descriptor
5. Convert the vector descriptor to a hash

== Step 1: Determine the foreground

#examples([Original], [Foreground: Otsu threshold @otsu_threshold_1979],
  "figures/maths/01-original.png",
  "figures/maths/02-foreground-whitened.png",
  "figures/photograph/01-original.png",
  "figures/photograph/02-foreground-whitened.png")

== Step 2: Normalise

#examples([Foreground], [Whole image fitted to $256 times 256$],
  "figures/maths/02-foreground-whitened.png",
  "figures/maths/03-normalized.png",
  "figures/photograph/02-foreground-whitened.png",
  "figures/photograph/03-normalized.png", borders: true)

== Step 3: Separate structure and detail components

#examples([Structure: Canny edges @canny_computational_1986], [Details: threshold mask],
  "figures/maths/04-structure.png",
  "figures/maths/05-details.png",
  "figures/photograph/04-structure.png",
  "figures/photograph/05-details.png")

== Step 4: Generate a vector descriptor

#examples([Structure], [Details],
  "figures/maths/06-arop-structure.png",
  "figures/maths/07-arop-details.png",
  "figures/photograph/06-arop-structure.png",
  "figures/photograph/07-arop-details.png")

== Step 4: AROP

#block[
#set par(justify: false)
#set text(size: 16pt)
*AROP* (angular radial orientation partitioning): each white pixel contributes to one of the orientation classes @zhang_sketch-based_2016

#v(12pt)
#grid(
  columns: (auto, 1fr), column-gutter: 30pt, align: horizon,
  align(center, image("figures/arop-values/maths-selected-region.png", height: 185pt)),
  align(center, image("figures/arop-values/maths-orientation-counts.png", width: 100%)),
  align(center, text(size: 13pt)[Selected region]),
  align(center, text(size: 13pt)[Number of points per orientation class]),
)

#v(12pt)
Repeat for all 32 regions: *32 $times$ 8 = 256 values* for both the detail and structure component.
]

== Step 5: Convert the vector descriptor to a hash
Each bit answers one question about the AROP counts

#haar-3d-examples()

#block[
#set text(size: 15pt)
#set par(justify: false)
- 3D Haar wavelet transform @chatzichristofis_accelerating_2010
- One bit per _question_
- Orientations can be split the same way, e.g. 0--90#sym.degree vs 90--180#sym.degree
- 255 questions per mask. MathHash keeps the 216 broadest: 432 bits total
]

= Benchmark
== The retrieval task

#retrieval-diagram()

#v(14pt)
#align(center, text(size: 16pt)[Repeat for every test image #sym.times every transformation, then average the scores])

== Datasets

#block[
#set par(justify: false)
#let example(path) = box(height: 110pt, align(center + horizon, rect(stroke: 0.5pt + luma(70%), inset: 2pt, image(path, height: 104pt))))
#let column(path, name, source, extra) = stack(spacing: 8pt,
  example(path),
  text(size: 17pt, weight: "bold", name),
  text(size: 13pt, fill: luma(30%), source),
  text(size: 13pt, extra),
)
#grid(
  columns: (1fr, 1fr, 1fr), column-gutter: 18pt, align: center + top,
  column("figures/maths/01-original.png", [Mathematical figures],
    [Openly licensed textbooks @josja_koopmans_mathematical_nodate],
    [Self-made dataset, published on the Radboud Data Repository]),
  column("figures/datasets/patent.png", [Patent drawings],
    [USPTO design patents @united_states_patent_and_trademark_office_patent_2026],
    [Line drawings similar to mathematical figures]),
  column("figures/photograph/01-original.png", [Photographs],
    [MIRFLICKR-25K @huiskes_mir_2008],
    [Test on a different kind of image as well]),
)

#v(12pt)
#align(center, text(size: 15pt)[3000 images each: 1800 train, 600 validation, 600 test, split by book, patent or photographer])
]

== Transformations

#block[
#set par(justify: false)
#set text(size: 16pt)
37 transformations across five categories
#table(
  columns: (auto, auto, 1fr), align: (left + horizon, center + horizon, left + horizon),
  inset: (x: 10pt, y: 8pt), stroke: none,
  fill: (x, y) => if y == 0 { luma(25%) } else if calc.odd(y) { luma(95%) },
  text(fill: white, weight: "bold")[Category], text(fill: white, weight: "bold")[Count], text(fill: white, weight: "bold")[Examples],
  [*Geometric*], [11], [Crops, padding, 5--10% shifts, $2 degree$ rotation],
  [*Photometric*], [11], [Brightness, contrast, gamma, illumination gradients, vignettes],
  [*Filtering and distortion*], [10], [Blur, JPEG, noise, sharpening, thicker or thinner lines],
  [*Resolution changes*], [2], [Downscaling by $2 times$ and $4 times$],
  [*Overlays*], [3], [Corner badge, logo, "SAMPLE" watermark],
)

#v(8pt)
- *Weighted scores:* average within each category, then over the five categories
- Per-transformation scores show _where_ each method struggles
]

== Metrics

#block[
#set par(justify: false)
- *MRR* (mean reciprocal rank): the average of 1/[rank of the original]
  #pad(left: 20pt, text(size: 16pt, fill: luma(30%))[Rank 1 #sym.arrow 1, rank 2 #sym.arrow 0.5, rank 10 #sym.arrow 0.1])
- *Recall\@5*: the share of queries with the original in the top 5
\
- *Confidence intervals*: we report the 95% confidence interval, with differences significant if this excludes 0
]

= Results
== Results

MathHash leads on figures and patents, VisHash on photos
#results-overview(primary-dark)

== Hard transformations

Only MathHash survives both of these hard transformations
#hardest-transformations()

#{
  set text(size: 13pt)
  let pic(path) = rect(stroke: 0.5pt + luma(70%), inset: 2pt, image(path, height: 62pt))
  let pair(name) = stack(dir: ltr, spacing: 8pt,
    pic("figures/" + name + "/01-original.png"),
    align(horizon, text(size: 18pt, fill: luma(40%), sym.arrow.r)),
    pic("figures/background/" + name + "-vignette.png"),
  )
  align(center, stack(dir: ltr, spacing: 28pt,
    align(horizon, text(fill: luma(30%))[*Vignette:* darkens the image \ towards the corners (here 70%)]),
    pair("maths"), pair("photograph")))
}

== Hard negatives

MathHash wins on most edits, but is near chance on axis labels

#grid(
  columns: (2.6fr, 1fr), column-gutter: 22pt, align: horizon,
  hard-negative-overview(examples: false),
  hard-negative-setup(),
)

= Discussion
== Design trade-offs

#block[
#set par(justify: false)
- Alignment helps with shifts, padding and crops, but hurts under vignetting. A failed alignment changes the image more than the transformation did
- Some variations (Extraction blur) help on certain books but hurts on others: results depend on the specific kinds of images, not only on the general image type
- Structure and detail components are both needed. At the same number of bits, together they beat either one alone
]

== Limitations

#block[
#set par(justify: false)
- Synthetic transformations, applied one at a time
- One known original per query
- Only 600 references of one image type
- Maths figures only from open textbooks
- Images from the same book are related, so the confidence intervals may be too narrow
]

= Conclusion
== Conclusion

#block[
#set par(justify: false)
- MathHash is the most robust hash on figures and patents. On photos, VisHash leads
- Which hash is best depends on the transformations you expect.
- MathHash is robust, but lacks the discriminative power to notice small text changes such as axis labels
]

== Future work

- Evaluate on naturally occurring duplicate pairs
- Make hashes sensitive to small text changes, such as axis labels
