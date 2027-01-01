# Day 07: Inkling, a neural network that reads handwriting

A neural network that learns to read handwritten digits, built without any AI libraries, and a page where you can draw a digit and watch it guess.

The goal is to answer one question: **how can a program learn something that nobody can write down as rules?**

![A hand-drawn 3, the 64 squares the network sees, and its guess](screenshot.png)

## The concept: learning from mistakes

Try to write a rule for what makes a 7 a 7. Everyone writes it differently, so every rule has exceptions. A neural network finds its own way:

1. **Guess.** A picture is 64 numbers, one for the darkness of each square. The network multiplies them by its **weights**, adds them up, and gives each digit a probability. The first weights are random, so the first guesses are bad.
2. **Measure the mistake.** The **loss** is one number. It is near 0 when the network is sure and right, and large when it is sure and wrong.
3. **Find the blame.** **Backpropagation** works backwards from the loss, and finds how much each weight added to it.
4. **Adjust.** **Gradient descent** moves each weight a tiny step in the direction that makes the loss smaller.

Here the four steps run 56,000 times: 1,400 pictures, 40 rounds.

The network has two layers and 2,410 adjustable numbers:

```
64 pixels  ->  32 hidden neurons  ->  10 digits
```

## Results

It reads **377 of 397** pictures (95.0%) that it never practised on. Training takes about 15 seconds.

`python3 inkling.py experiment` shows what makes the difference:

| Learning from | Practice pictures | Exam pictures |
| --- | --- | --- |
| 20 pictures | 100.0% | 62.2% |
| 100 pictures | 100.0% | 77.3% |
| 400 pictures | 100.0% | 90.7% |
| 1,400 pictures | 100.0% | 91.9% |
| 1,400 pictures, wobbled | 99.2% | **95.0%** |
| 200 pictures with mixed-up answers | 100.0% | 9.3% |
| 1,400 pictures, leaky exam | 99.9% | 97.2% |

- **Practice marks mean little.** With the answers mixed up, the network still scored 100% on practice. It memorised nonsense, and in the exam it did no better than blind guessing (10%). This is **overfitting**.
- **More examples help.** So does changing them a little. Each round leans, stretches and shifts every picture, because a wobbly 7 is still a 7. This is **data augmentation**.
- **A leaky exam flatters you.** The pictures are stored roughly writer by writer. Shuffling them first puts the same person's writing in both practice and exam, and the score rises to 97.2%. That number looks better and tells you less. This is **data leakage**.

Your numbers may differ slightly on another version of Python.

## Features

- Draw with a mouse, finger or pen, and see the guess change as you draw
- See the 64 squares that the network sees
- Look through real exam pictures, including the ones it gets wrong
- Works by double-clicking a file, without an internet connection
- Works on phones and in dark mode

## Tech stack

Python 3.10 or newer for the learning, and HTML, CSS and JavaScript for the page. No libraries. The page's tests use Node.js 20 or newer.

## Usage

```bash
git clone https://github.com/mumtahina-tushi/daily-builds.git
cd daily-builds/DAY-07
```

Double-click `index.html` to draw. A trained network is included. To teach a new one:

```bash
python3 inkling.py train        # learn from the start, and save the network
python3 inkling.py exam         # mark it on unseen pictures, and show its mistakes
python3 inkling.py experiment   # repeat the table above
```

## Tests

```bash
python3 -m unittest -v
node --test
```

There are 21 tests in Python and 6 in JavaScript. The most important one checks backpropagation. It nudges each weight of a small network by a tiny amount, measures how the loss really changes, and compares that with the answer from the formula. Without this check, a mistake in the formula can hide, because a slightly wrong network often still learns something.

## How it works

| File | Job |
| --- | --- |
| [inkling.py](inkling.py) | The network, the learning and the commands |
| [digits.csv](digits.csv) | 1,797 pictures: the right answer, then 64 pixels from 0 to 16 |
| [model.js](model.js) | The trained weights and the exam pictures, written by `train` |
| [reader.js](reader.js) | Turns a drawing into 64 pixels, and makes the guess in the browser |
| [app.js](app.js), [index.html](index.html) | The page |

**The hardest part was the drawing, not the network.** At first it scored well in the exam but misread simple drawings of a 1. The practice pictures all hold about the same amount of ink, so a thin digit like 1 has thick lines. The pad drew every digit with the same pen. `shrink` now makes the pen thicker or thinner until the amount of ink matches.

## Limitations

- It always names a digit. Draw a heart and it will still answer, because "not a digit" was never one of its choices.
- It usually reads an open-topped 4 as a 9.
- It reads one English digit at a time, not Bangla digits or longer numbers.
- All the pictures come from 13 people, so many styles of handwriting are missing.
- The split between practice and exam is not exactly between two writers, so one person may be in both.

## Learning outcomes

- How a neural network guesses, and how backpropagation and gradient descent teach it
- Checking a formula by measuring the real change
- Overfitting, data augmentation and data leakage
- Why a program can do well in the exam and badly in real use

## Future improvements

- Learn Bangla digits
- Add a way to say "I don't know"
- Use convolution, which looks for the same small shapes everywhere in a picture

## Data

Alpaydin, E. and Kaynak, C. (1998). [Optical Recognition of Handwritten Digits](https://doi.org/10.24432/C50P49). UCI Machine Learning Repository, CC BY 4.0. `digits.csv` is the copy in scikit-learn, saved as text with the answer moved to the front.

Built with Claude as a coding mentor.
