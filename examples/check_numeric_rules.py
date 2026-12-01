"""Finite checks supporting the interval-transfer derivations in the section Why an Analysis Is Correct.

This checks a bounded universe; it is not a proof for arbitrary integers.
"""
import json


def square_interval(lower, upper):
    if lower > upper:
        return None
    endpoints = (lower * lower, upper * upper)
    return (0 if lower <= 0 <= upper else min(endpoints), max(endpoints))


def check(bound=8):
    cases = 0
    first_bad_naive = None
    for lower in range(-bound, bound + 1):
        for upper in range(lower, bound + 1):
            abstract_lower, abstract_upper = square_interval(lower, upper)
            naive_lower, naive_upper = sorted((lower * lower, upper * upper))
            for value in range(lower, upper + 1):
                cases += 1
                actual = value * value
                if not abstract_lower <= actual <= abstract_upper:
                    raise AssertionError((lower, upper, value, actual))
                if first_bad_naive is None and not naive_lower <= actual <= naive_upper:
                    first_bad_naive = dict(interval=[lower, upper], input=value,
                                           output=actual,
                                           naive_interval=[naive_lower, naive_upper])
    return dict(bound=bound, concrete_membership_checks=cases,
                corrected_rule='passed', naive_counterexample=first_bad_naive,
                scope='finite validation only; general proof is in the section Why an Analysis Is Correct')


if __name__ == '__main__':
    print(json.dumps(check(), indent=2))
