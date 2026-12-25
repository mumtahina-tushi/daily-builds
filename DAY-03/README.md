# Day 03: Spam Filter

A small machine learning program that learns to recognise spam text messages from examples.

Nobody writes the rules. The program counts words in thousands of labelled messages and works out for itself which ones point to spam. It uses **Naive Bayes**, a classic method for sorting text.

## Features

- Learns from 5,160 different real messages in under a second
- Judges any message and shows which words led to the decision
- Measures itself on messages it has never seen
- Shows the strongest signs of spam and of normal messages ("ham")
- Lets you choose how sure it must be before calling something spam

## Tech stack

Python 3.9+ (standard library only) and `unittest`. The learning is written from scratch, without a machine learning library.

## Installation

```bash
git clone https://github.com/mumtahina-tushi/daily-builds.git
cd daily-builds/DAY-03
```

There are no packages to install.

## Usage

```bash
python3 spam_filter.py check "Congratulations! You won a free prize. Call 09061234567 now"
python3 spam_filter.py evaluate
python3 spam_filter.py words
```

Example output of `check`:

```text
SPAM (score 100.0%)

Strongest clues:
  <long number>   891.8x more common in spam
  prize           563.6x more common in spam
  won             451.1x more common in spam
  congratulations 45.5x more common in spam
  free            18.4x more common in spam
```

By default a message needs a score of 90% to be called spam. To change this, put `--threshold` before the command:

```bash
python3 spam_filter.py --threshold 0.5 evaluate
```

| Exit code | Meaning |
| --- | --- |
| 0 | Success (for `check`: not spam) |
| 1 | `check` found spam |
| 2 | The program could not run |

## Results

Trained on 4,128 messages and tested on 1,032 others:

| | Always say "ham" | Spam Filter |
| --- | --- | --- |
| Accuracy | 86.7% | 98.1% |
| Spam caught (recall) | 0% | 97.1% |
| Flagged messages that were spam (precision) | none flagged | 89.3% |

It missed 4 of 137 spam messages and wrongly flagged 16 of 895 normal ones. Over 20 different shuffles, accuracy stayed between 98.0% and 99.2%, and precision between 85% and 95%.

### The bug that testing found

The first version was only 84.5% accurate, which is **worse than always saying "ham"**. It raised 159 false alarms.

The cause was smoothing, the small number added so that no word has a count of zero. Adding 1 to both groups looks fair, but spam is the smaller group, so 1 extra message is a bigger share of it. Every rare word looked like spam. Dividing the extra message in proportion to the size of each group cut the false alarms to 29. Raising the threshold from 50% to 90% then cut them to 16.

The problem showed up in the test results, but both fixes were compared using only the training messages, to keep the test as fair as possible.

## Tests

```bash
python3 -m unittest -v
```

The 20 tests cover splitting text into words, a probability worked out by hand, the smoothing bug, the measurements, bad input and the quality of the filter on real messages.

## How it works

1. **Clean:** repeated messages are removed, so the same text cannot be in both training and testing.
2. **Split:** 80% of the messages are for learning and 20% are kept hidden for testing.
3. **Learn:** for each word, count how many spam and ham messages contain it.
4. **Weigh:** compare the two shares. A word more common in spam gets a positive weight.
5. **Judge:** start from how common spam is, then add the weight of each word in the message.
6. **Measure:** compare the answers for the hidden messages with their true labels.

## Limitations

- The messages are in English, were collected before 2012 and are mostly from the UK and Singapore. It does not understand Bangla, and modern scams may look different.
- The score is usually too confident, because words are treated as separate clues when they often come together. Read 99% as "strong", not as a true probability.
- It ignores word order, so "not free" and "free" give almost the same clue.
- Do not rely on it to decide whether a real message is safe.

## Learning outcomes

- Understanding how a program can learn rules from examples
- Using Bayes' rule, smoothing and logarithms
- Splitting data so that a test is honest
- Measuring with precision and recall, and comparing with a simple baseline
- Finding the cause of a poor result instead of hiding it

## Future improvements

- Collect Bangla and Banglish examples, and teach the program to split Bangla words
- Use pairs of words, such as "free prize", as clues
- Learn from corrections made by the user

## Data

`messages.tsv` is the [SMS Spam Collection](https://doi.org/10.24432/C5CC84) by Tiago Almeida and José María Gómez Hidalgo (UCI Machine Learning Repository, 2011), shared under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The messages are real, and some contain adult or offensive language. Do not call the numbers or open the links in them.

Built with Claude as a coding mentor.
