#let radboud-thesis(
  title: [Title],
  subtitle: [Subtitle],
  authors: ((name: "Author", student-number: "s1234567"), (name: "Author2", student-number: "s1237654")),
  supervisors: ((title: "Supervisor", name: "Dr. Dewey Duck"), (title: "Second reader", name: "Prof. Dr. Louie Duck")),
  abstract: [],
  thesis-type: none,
  report-type: none,
  study: "Computing Science",
  date: datetime.today(),
  show_chapter: true,
  body,
) = {
  set document(
    title: title,
    author:  ""
  )

  set par(justify: true)

  show figure.where(kind: table): set figure.caption(position: top)

  set heading(numbering: "1.1")
  show heading.where(level: 1): set heading(supplement: [Chapter])
  
  show heading.where(level: 1): it => {

    if it.numbering != none {
      // colbreak(weak: true)
      v(1em)
      if show_chapter {
        block(text(size: 20pt, [Chapter #counter(heading).display()]))
      } else {
        block(text(size: 20pt, [#counter(heading).display() #it.body]))
      }
      v(0.25em)
    } else {
      block(text(size: 26pt, [#it.body]))
    }
    v(0.2em)
  }

  show outline: it => {
    show heading: pad.with(bottom: 1.25em)
    it
  }

  show outline.entry.where(level: 1): set outline.entry(fill: none)
  show outline.entry.where(level: 1): set block(above: 1.35em)
  show outline.entry.where(level: 1): set text(weight: "bold")

  show outline.entry.where(level: 2).or(outline.entry.where(level: 3)): set outline.entry(
    fill: repeat(justify: true, gap: 0.5em)[.],
  )

  show outline.entry.where(level: 2).or(outline.entry.where(level: 3)): it => link(
    it.element.location(),
    it.indented(
      gap: 1em,
      it.prefix(),
      it.body() + box(width: 1fr, inset: (left: 5pt), it.fill) + box(width: 1.5em, align(right, it.page())),
    ),
  )

  set page(numbering: none)

  align(center)[
    #set par(justify: false)
    #{
    if report-type != none {
      text(size: 17pt)[#smallcaps[#report-type]]
    } else if thesis-type != none {
      text(size: 17pt)[#smallcaps[#thesis-type\ #study]]
    } else {
      []
    }
  }
    #image("Logo_Radboud_University.svg", width: 25mm)
    #text(size: 14pt)[#smallcaps[Radboud University Nijmegen]]
    #v(2em)
    #line(length: 100%, stroke: 0.4mm)
    #v(.5em)
    #text(size: 24pt, weight: "bold", hyphenate: false)[#title]\
    #text(size: 14pt)[#smallcaps[#subtitle]]
    #v(.5em)
    #line(length: 100%, stroke: 0.4mm)
    #v(2em)
    #{
      if supervisors.len() == 0 {
        grid(
          columns: (100%),
          align(left)[
            Authors:
    
            #for s in authors [
              #s.name\
              #s.student-number
              #v(1em)
            ]
          ],
        )
      } else {
        grid(
          columns: (45%, 45%),
          align(left)[
            #for s in authors [
              #s.name\
              #s.student-number
              #v(1em)
            ]
          ],
          align(right)[
            #for (title, name) in supervisors [
              *#title*\
              #name
              #v(1em)
            ]
          ],
        )
      }
    }
    #v(1fr)
    #text(size: 12pt)[#date.display("[month repr:long] [day], [year]")]
  ]


  if abstract != none {
    pagebreak()
    v(-8.5em)
    align(center + horizon)[
      #block([*Abstract*])
      #v(1em)
      #align(left, abstract)
    ]
  
    pagebreak()
  }
  body
}

#let appendix(body) = {
  set heading(numbering: "A.1", supplement: [Appendix])
  show heading.where(level: 1): set heading(supplement: [Appendix])
  show heading.where(level: 1): it => {
    if it.numbering != none {
      block(text(size: 20pt, [Appendix #counter(heading).display()]))
      v(0.25em)
    }
    block(text(size: 26pt, [#it.body]))
    v(0.5em)
  }
  counter(heading).update(0)
  body
}
