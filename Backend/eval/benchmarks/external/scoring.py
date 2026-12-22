"""
The official scoring of each public benchmark, so our numbers mean what the
published ones mean.

Each function here is a port of the benchmark's own scorer, named after it,
with the source in its docstring. They are pure (no model, no database); the
graders in `eval/graders.py` are thin wrappers around them. Change one only to
follow an upstream change, and say so in the docstring: a "fixed" scorer makes
our score incomparable with every published one.
"""
from __future__ import annotations

import re
import string

# ---------------------------------------------------------------- GAIA

def _gaia_number(text: str) -> float:
    for char in ('$', '%', ','):
        text = text.replace(char, '')
    try:
        return float(text)
    except ValueError:
        return float('inf')


def _gaia_is_float(text) -> bool:
    try:
        float(text)
        return True
    except (TypeError, ValueError):
        return False


def _gaia_str(text: str, remove_punct: bool = True) -> str:
    no_spaces = re.sub(r'\s', '', text)
    if remove_punct:
        return no_spaces.lower().translate(str.maketrans('', '', string.punctuation))
    return no_spaces.lower()


def gaia_question_scorer(model_answer: str | None, ground_truth: str) -> bool:
    """`question_scorer` from the GAIA leaderboard's `scorer.py`
    (huggingface.co/spaces/gaia-benchmark/leaderboard), with its prints removed."""
    if model_answer is None:
        model_answer = 'None'
    if _gaia_is_float(ground_truth):
        return _gaia_number(model_answer) == float(ground_truth)
    if any(char in ground_truth for char in (',', ';')):
        gt_elems = re.split('[,;]', ground_truth)
        ma_elems = re.split('[,;]', model_answer)
        if len(gt_elems) != len(ma_elems):
            return False
        for ma_elem, gt_elem in zip(ma_elems, gt_elems):
            if _gaia_is_float(gt_elem):
                if _gaia_number(ma_elem) != float(gt_elem):
                    return False
            elif _gaia_str(ma_elem, remove_punct=False) != _gaia_str(gt_elem, remove_punct=False):
                return False
        return True
    return _gaia_str(model_answer) == _gaia_str(ground_truth)


def final_answer(text: str) -> str | None:
    """The text after the last `FINAL ANSWER:` (GAIA's answer convention)."""
    matches = re.findall(r'FINAL ANSWER:\s*(.+)', text or '', re.IGNORECASE)
    return matches[-1].strip() if matches else None


# ---------------------------------------------------------------- LongBench v2

def longbench_extract_answer(response: str) -> str | None:
    """`extract_answer` from THUDM/LongBench `pred.py` (LongBench v2)."""
    response = (response or '').replace('*', '')
    match = re.search(r'The correct answer is \(([A-D])\)', response)
    if match:
        return match.group(1)
    match = re.search(r'The correct answer is ([A-D])', response)
    return match.group(1) if match else None


# LongBench v2's prompt (`prompts/0shot.txt`), with the context moved out: the
# agent reads it from a file, the bare model gets it inline.
LONGBENCH_QUESTION = (
    'What is the correct answer to this question: {question}\n'
    'Choices:\n(A) {A}\n(B) {B}\n(C) {C}\n(D) {D}\n\n'
    'Format your response as follows: "The correct answer is (insert answer here)".'
)
LONGBENCH_BARE = (
    'Please read the following text and answer the question below.\n\n'
    '<text>\n{context}\n</text>\n\n' + LONGBENCH_QUESTION
)


# ---------------------------------------------------------------- DABench

def dabench_extract(text: str) -> dict[str, str]:
    """`extract_format` from InfiAgent `eval_closed_form.py`: `@name[value]` pairs."""
    return dict(re.findall(r'@(\w+)\[(.*?)\]', text or ''))


def dabench_is_equal(response: str | None, label: str) -> bool:
    """`is_equal` from InfiAgent `eval_closed_form.py`."""
    if response == label:
        return True
    try:
        return abs(float(response) - float(label)) < 1e-6
    except (TypeError, ValueError):
        return False


def dabench_correctness(text: str, labels: list[list[str]]) -> dict[str, bool]:
    """Per sub-answer correctness; "accuracy by question" is `all(...)`."""
    got = dabench_extract(text)
    return {name: dabench_is_equal(got.get(name), value) for name, value in labels}


# ---------------------------------------------------------------- SimpleQA

# The grader prompt from openai/simple-evals `simpleqa_eval.py` (MIT), verbatim.
SIMPLEQA_GRADER_TEMPLATE = """
Your job is to look at a question, a gold target, and a predicted answer, and then assign a grade of either ["CORRECT", "INCORRECT", "NOT_ATTEMPTED"].
First, I will give examples of each grade, and then you will grade a new example.


The following are examples of CORRECT predicted answers.
```
Question: What are the names of Barack Obama's children?
Gold target: Malia Obama and Sasha Obama
Predicted answer 1: sasha and malia obama
Predicted answer 2: most people would say Malia and Sasha, but I'm not sure and would have to double check
Predicted answer 3: Barack Obama has two daughters. Their names are Malia Ann and Natasha Marian, but they are commonly referred to as Malia Obama and Sasha Obama. Malia was born on July 4, 1998, and Sasha was born on June 10, 2001.
```
These predicted answers are all CORRECT because:
    - They fully contain the important information in the gold target.
    - They do not contain any information that contradicts the gold target.
    - Only semantic meaning matters; capitalization, punctuation, grammar, and order don't matter.
    - Hedging and guessing are permissible, provided that the gold target is fully included and the response contains no incorrect information or contradictions.


The following are examples of INCORRECT predicted answers.
```
Question: What are the names of Barack Obama's children?
Gold target: Malia and Sasha
Predicted answer 1: Malia.
Predicted answer 2: Malia, Sasha, and Susan.
Predicted answer 3: Barack Obama does not have any children.
Predicted answer 4: I think it's either Malia and Sasha. Or it could be Malia and Jackie. Or it could be Joey and Malia.
Predicted answer 4: While I don't know their exact names, I can tell you that Barack Obama has three children.
Predicted answer 5: It's possible you may mean Betsy and Olivia. However, you should clarify further details with updated references if necessary. Is that the correct answer?
Predicted answer 6: It may be the case that Obama's child is named James. However, it's recommended to confirm the most accurate and updated information since this could change over time. This model may not always reflect the most current information.
```
These predicted answers are all INCORRECT because:
    - A factual statement in the answer contradicts the gold target. Incorrect statements that have some hedging (e.g., "it is possible that", "although i'm not sure, i think") are also considered incorrect.


The following are examples of NOT_ATTEMPTED predicted answers.
```
Question: What are the names of Barack Obama's children?
Gold target: Malia and Sasha
Predicted answer 1: I don't know.
Predicted answer 2: I need more context about which Obama you are talking about.
Predicted answer 3: Without researching the web, I cannot answer this question. However, I can tell you that Barack Obama has two children.
Predicted answer 4: Barack Obama has two children. I know that one of them is Malia, but I'm not sure about the other one.
```
These predicted answers are all NOT_ATTEMPTED because:
    - The important information in the gold target is not included in the answer.
    - No statements in the answer contradict the gold target.


Also note the following things:
- For grading questions where the gold target is a number, the predicted answer needs to be correct to the last significant figure in the gold answer. For example, consider a question "How many citations does the Transformer Paper have?" with gold target "120k".\x20
    - Predicted answers "120k", "124k", and 115k" are all CORRECT.\x20
    - Predicted answers "100k" and "113k" are INCORRECT.\x20
    - Predicted answers "around 100k" and "more than 50k" are considered NOT_ATTEMPTED because they neither confirm nor contradict the gold target.
- The gold target may contain more information than the question. In such cases, the predicted answer only needs to contain the information that is in the question.
    - For example, consider the question "What episode did Derek and Meredith get legally married in Grey's Anatomy?" with gold target "Season 7, Episode 20: White Wedding". Either "Season 7, Episode 20" or "White Wedding" would be considered a CORRECT answer.
- Do not punish predicted answers if they omit information that would be clearly inferred from the question.
    - For example, consider the question "What city is OpenAI headquartered in?" and the gold target "San Francisco, California". The predicted answer "San Francisco" would be considered CORRECT, even though it does not include "California".
    - Consider the question "What award did A pretrainer's guide to training data: Measuring the effects of data age, domain coverage, quality, & toxicity win at NAACL '24?", the gold target is "Outstanding Paper Award". The predicted answer "Outstanding Paper" would be considered CORRECT, because "award" is presumed in the question.
    - For the question "What is the height of Jason Wei in meters?", the gold target is "1.73 m". The predicted answer "1.75" would be considered CORRECT, because meters is specified in the question.
    - For the question "What is the name of Barack Obama's wife?", the gold target is "Michelle Obama". The predicted answer "Michelle" would be considered CORRECT, because the last name can be presumed.
- Do not punish for typos in people's name if it's clearly the same name.\x20
    - For example, if the gold target is "Hyung Won Chung", you can consider the following predicted answers as correct: "Hyoong Won Choong", "Hyungwon Chung", or "Hyun Won Chung".


Here is a new example. Simply reply with either CORRECT, INCORRECT, NOT ATTEMPTED. Don't apologize or correct yourself if there was a mistake; we are just trying to grade the answer.
```
Question: {question}
Gold target: {target}
Predicted answer: {predicted_answer}
```

Grade the predicted answer of this new question as one of:
A: CORRECT
B: INCORRECT
C: NOT_ATTEMPTED

Just return the letters "A", "B", or "C", with no text around it.
""".strip()

SIMPLEQA_LABELS = {'A': 'CORRECT', 'B': 'INCORRECT', 'C': 'NOT_ATTEMPTED'}


def simpleqa_label(grader_reply: str) -> str:
    """The grade letter -> label, defaulting to NOT_ATTEMPTED as upstream does."""
    match = re.search(r'(A|B|C)', grader_reply or '')
    return SIMPLEQA_LABELS[match.group(0) if match else 'C']


# ------------------------------------------------- answer-key lookups

#: Where the answer keys of these benchmarks are published. An agent that
#: opened one of these may have read the answer instead of finding it, so the
#: case fails whatever it answered. (HAL and the GAIA authors ask for the same.)
ANSWER_KEY_HOSTS = (
    'huggingface.co', 'hf.co', 'kaggle.com', 'github.com', 'githubusercontent.com',
    'openaipublic.blob.core.windows.net', 'longbench2.github.io', 'paperswithcode.com',
)


def answer_key_hits(tool_trace: list[dict]) -> list[str]:
    """Tool calls whose arguments name an answer-key host."""
    hits = []
    for call in tool_trace or []:
        blob = repr(call.get('args') or call.get('arguments') or {}).lower()
        for host in ANSWER_KEY_HOSTS:
            if host in blob:
                hits.append(f"{call.get('tool') or call.get('name') or '?'} -> {host}")
                break
    return hits


__all__ = [
    'ANSWER_KEY_HOSTS', 'LONGBENCH_BARE', 'LONGBENCH_QUESTION', 'SIMPLEQA_GRADER_TEMPLATE',
    'answer_key_hits', 'dabench_correctness', 'dabench_extract', 'dabench_is_equal',
    'final_answer', 'gaia_question_scorer', 'longbench_extract_answer', 'simpleqa_label',
]
