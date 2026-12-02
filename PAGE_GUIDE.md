# Kosika Page Guide

Kosika can describe a whole page, not only a scene. A program builds a page
record; `kosika page` checks it and writes one self-contained web file. Like
motion, it is an experiment: nothing is fetched from anywhere and no script
runs in the file - the motion is SVG's own and the glass and reveals are CSS.

## Running Page Programs

```bash
# Check a page program
kosika check examples/motion/site.kos

# Generate the page
kosika page examples/motion/site.kos --input examples/motion/site_input.json --out site.html

# Test a page program
kosika test examples/motion/site.kos
```

## The Page Record

```kosika
record Page {
  title: Text       // Browser title
  brand: Text       // Name in the pill at the top
  kicker: Text      // Small line above the hero heading
  heading: Text     // The big hero heading
  sub: Text         // Paragraph under the heading
  background: Text  // Page colour, like #05030a
  ink: Text         // Main text colour
  accent: Text      // Gradient start for headings and glows
  accent2: Text     // Gradient end
  sections: Section[]
}
```

The colour fields may be left out; the page then wears its default dark
glass with a blue-to-violet gradient.

## The Section Record

```kosika
record Section {
  kind: Text     // "words", "cards" or "scene"
  heading: Text  // Section heading
  text: Text     // Lead paragraph
  items: Card[]  // For kind: "cards" - records of title and text
  scene: Scene   // For kind: "scene" - a motion scene (see MOTION_GUIDE.md)
}
```

- `words` is a heading and a paragraph.
- `cards` is a grid of glass cards that lift when hovered.
- `scene` embeds a motion scene - the council of agent orbs, say - in a
  glass stage. The scene is checked the same way `kosika motion` checks it,
  and its problems are carried up with the section's name.

## Example: A Site With a Living Council

`examples/motion/site.kos` builds a hero, a row of feature cards, the
council of agent orbs from `MOTION_GUIDE.md`, and a closing words section,
all in one page record. Generate it with the command above and open the
file: the hero fades up, sections rise as they enter view (in browsers with
CSS scroll-driven animations; everywhere else they are simply there), and
the orbs talk.

## Checking

A page that cannot play says exactly why, in words, before any file is
written: a missing heading, a colour that is not a colour, a cards section
with no items, a scene with a shape problem of its own. `check_page` returns
the full list; `kosika page` prints the first twenty and writes nothing.
