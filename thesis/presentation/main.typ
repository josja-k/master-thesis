// Slide styling based on academic-conf-pre 0.1.0.
// LTeX: language=en-GB
#import "results-comparison.typ": results-comparison
#import "transformation-results.typ": transformation-results
#import "results-overview.typ": results-overview
#import "transformation-highlights.typ": hardest-transformations, per-image-type
#import "evaluation-details.typ": ablation-overview, oracle-overview, hard-negative-overview, backup-ablations, backup-pdq, backup-weighting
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
    ([Daily Supervisor], [Edmar Schut, Dedicon]),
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
#set list(marker: [◦])
#show figure.caption: set text(size: 0.6em)
#show footnote.entry: set text(size: 0.6em)
#show figure.where(kind: table): set figure.caption(position: top)
// Author-year citations read better on slides than bare numbers.
#set cite(style: "chicago-author-date")
#show cite: set text(size: 0.65em, fill: luma(35%))

#let navigation = context {
  let sections = query(<presentation-section>)
  let current = sections.filter(section => section.location().page() <= here().page()).last(default: none)
  box(fill: black, width: 100%, height: 39.6pt, align(center + horizon, {
    set text(size: 11pt)
    for section in sections {
      h(1em)
      link(section.location(), text(fill: if section == current { white } else { gray }, section.value))
    }
  }))
}

#let footer = box(fill: black, width: 100%, height: 16.5pt, align(horizon, {
  set text(size: 11pt, fill: white)
  grid(
    columns: (25%, 25%, 1fr, 5em),
    align: center,
    info.author,
    display-date,
    info.short-title,
    context counter(page).display("1 / 1", both: true),
  )
}))

// Backup slides are listed on the backup index slide and link back to it.
#let slide(title: none, section: none, backup: false, body) = {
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
    margin: (x: side-margin, top: 88pt, bottom: 17pt),
    header-ascent: 0pt,
    footer-descent: 0pt,
    header: align(top, pad(x: -side-margin, stack(
      navigation,
      if title != none {
        box(
          width: 100%,
          height: 39.6pt,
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
    #align(horizon, block(width: 100%, breakable: false, body))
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
    #text(size: 1.5em, fill: white, weight: "bold")[Thank you for your attention]
  ]
  Any questions?
]

#slide(title: [Backup slides])[
  #metadata(none) <backup-index>
  #context {
    set text(size: 18pt)
    set par(justify: false)
    grid(
      columns: (auto, 1fr), column-gutter: 1em, row-gutter: 0.9em,
      ..query(<backup-slide>).map(entry => {
        let page = str(counter(page).at(entry.location()).first())
        (
          link(entry.location(), text(fill: luma(45%), page)),
          link(entry.location(), entry.value),
        )
      }).flatten(),
    )
  }
]

#deck(backup: true, [
== MRR per transformation, mathematical figures
#transformation-results()

== Pairwise MRR differences, mathematical figures
#results-comparison(primary-dark)

== Pairwise Recall\@5 differences, mathematical figures
#results-comparison(primary-dark, metric: "Recall@5")

== Pairwise MRR differences, photographs
#results-comparison(primary-dark, dataset: "flickr")

== All ablations
#backup-ablations()

== Aligned PDQ variants
#backup-pdq()

== Sensitivity to weighting, photographs
#backup-weighting()
])

#slide(title: [References], backup: true)[
  #set text(size: 11pt)
  #set par(justify: false)
  #bibliography("../bibliography.bib", title: none, style: "chicago-author-date")
]
]

// Below, = names a section and == starts a slide.
#show: body => deck(body) + closing-slide

= Goal
== Perceptual hashing

How similar are these images?

Difficult for computers

== Perceptual hashing

Image $arrow$ hash

The more similar the hashes, the more similar the images are according to that algorithm.

== Perceptual hashing at Dedicon

Dedicon is a foundation that makes works accessible for people who are visually impaired or have reading disabilities.

- Processing textbooks
- Images turned into text descriptions, tactile versions, etc.
- Images often extracted via screenshots
- Duplicate images duplicate work

Goal: Detect these duplicates

== Existing algorithms

Many existing algorithms:
- PDQ @dalins_pdq_2019
- aHash, dHash, pHash @krawetz_looks_2011
- VisHash @oyen_vishash_2021

== Problem

These algorithms were not designed for mathematical figures, and sometimes perform poorly on these images @oyen_vishash_2021.

= MathHash
== New method

New method: *MathHash*

== Steps

1. Determine the foreground
2. Normalise
3. Separate structure and details
4. Generate a vector descriptor
5. Convert the vector descriptor to a hash

== Determine the foreground

#examples([Original], [Foreground: Otsu threshold @otsu_threshold_1979],
  "figures/maths/01-original.png",
  "figures/maths/02-foreground-whitened.png",
  "figures/photograph/01-original.png",
  "figures/photograph/02-foreground-whitened.png")

== Normalise

#examples([Foreground], [Whole image fitted to 256 × 256],
  "figures/maths/02-foreground-whitened.png",
  "figures/maths/03-normalized.png",
  "figures/photograph/02-foreground-whitened.png",
  "figures/photograph/03-normalized.png", borders: true)

== Separate structure and details

#examples([Structure: Canny edges @canny_computational_1986], [Details: threshold mask],
  "figures/maths/04-structure.png",
  "figures/maths/05-details.png",
  "figures/photograph/04-structure.png",
  "figures/photograph/05-details.png")

== Generate a vector descriptor

#examples([Structure], [Details],
  "figures/maths/06-arop-structure.png",
  "figures/maths/07-arop-details.png",
  "figures/photograph/06-arop-structure.png",
  "figures/photograph/07-arop-details.png")

== AROP

#block[
#set par(justify: false)
#set text(size: 16pt)
Each white pixel contributes to one of the orientation classes @zhang_sketch-based_2016

#v(12pt)
#grid(
  columns: (auto, 1fr), column-gutter: 30pt, align: horizon,
  align(center, image("figures/arop-values/maths-selected-region.png", height: 185pt)),
  align(center, image("figures/arop-values/maths-orientation-counts.png", width: 100%)),
  align(center, text(size: 13pt)[Selected region]),
  align(center, text(size: 13pt)[Number of points per orientation class]),
)

#v(12pt)
Repeat for all 32 regions: *32 $times$ 8 = 256 values* per side.
]

== What do we have now?

- We have: two lists of 256 numbers
- One for the structure, one for the details
\
- We want: a hash of $K$ bits, for example $K = 432$ or $K = 256$ bits
- How do we get there? The Haar wavelet transform

== Convert the vector descriptor to a hash
The Haar wavelet transform @chatzichristofis_accelerating_2010

#block[
#set text(size: 15pt)
#set par(justify: false)

#v(6pt)
#align(center, image("figures/haar-generic/haar-brackets.png", width: 100%, height: 215pt, fit: "contain"))
#v(5pt)

Positive $arrow$ 1, otherwise $arrow$ 0.
From small to large: *1010111* \

MathHash uses a 3D variant of the Haar wavelet transform

]

= Results

== Testing
#block[
#set par(justify: false)
#grid(
  columns: (1.4fr, 1fr), column-gutter: 30pt,
  [
    - Three datasets
    #pad(left: 30pt)[
      1. Mathematical figures @josja_koopmans_mathematical_nodate
      2. Patent drawings @united_states_patent_and_trademark_office_patent_2026
      3. Photographs @huiskes_mir_2008
    ]
    - Metrics: MRR and Recall\@5
  ],
  [
    - 37 transformations
    #pad(left: 30pt)[
      - Translation
      - Compression
      - Brightness / contrast variations
      - Cropping
      - Blur
      - etc.
    ]
  ],
)
]

== Results

MathHash leads on figures and patents, VisHash on photos
#results-overview(primary-dark)

== Hard transformations

Only MathHash survives all three hard transformations
#hardest-transformations()

== Vignette

Vignette breaks VisHash on line drawings, not on photos
#per-image-type()

== Ablation study

Alignment and extraction blur hurt on every dataset
#ablation-overview()

== Content-adaptive hashing

What if we picked a different hash based on the image?

#oracle-overview()

== Hard negatives

MathHash spots most content edits, but misses axis-label changes

#hard-negative-overview()

= Conclusion and next steps
== Conclusion

- The transformation matters more than the image type
- MathHash is very robust to different transformations
- MathHash handles misalignment relatively well

== Next steps

- Explore how we can use this in practice
- Finish the thesis
