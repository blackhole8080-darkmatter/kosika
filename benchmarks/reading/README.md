# Python and Go read into Kosika

    kosika translate FILE.py|FILE.go [--function NAME] [--output FILE.kos]

The other way round from [the experts](../experts/README.md). A function is read
into Kosika, then the original and the reading are run on about 60 made-up
inputs. Only those that answered alike are written, each with a test made of
answers the original gave. The rest are named, with the reason. No model is used.

The reader has a closed list of what it understands and refuses anything else
before running it. The original is run in its own process, so read a file only
if you would run the functions in it. Go code needs Go installed.

## How much it reads

Typed functions were split in two halves by a hash of their names. The reader
was improved while looking at one half. The other half was run afterwards.

| Unseen half | Functions | Same answers | of these, plain English letters only |
|---|---|---|---|
| Python: this repository, the standard library, installed packages | 423 | 134 (32%) | 5 |
| Go: the standard library | 673 | 152 (23%) | 53 |

On the half used for building: Python 127 of 439, Go 143 of 675. Only functions
whose parameters and results have types the reader knows are counted.

The 286 readings were tried again on five more sets of inputs. All held.

**Plain English letters only.** Go counts the bytes of a text and Kosika its
letters, so `len("é")` is 2 in Go and 1 in Kosika. The first version trusted the
inputs to show this, and called one such function proved. It is now taken from
the code: a function that measures, cuts or indexes a text in Go always carries
the note.

After the first unseen Go run only that labelling changed, not what is read.

## What this does not show

- The same on 60 inputs is evidence, not a proof for every input.
- Results made with roots, powers or sums of decimals are compared to 9 places.
- Not read: classes and methods, functions with several results in Go, regular
  expressions, files and the network, functions inside functions, bit operators,
  Go's sized whole numbers such as `uint32`, going through a Go map (its order
  changes every run), and changing a list that belongs to the caller.
- Kosika numbers are float64, so whole numbers past 2^53 lose digits.

## Run it again

    python benchmarks/reading/python_corpus.py test out.json
    python benchmarks/reading/go_corpus.py test out.json

Both run functions they find on this machine, but only ones the reader fully
understood. The totals depend on what is installed.
