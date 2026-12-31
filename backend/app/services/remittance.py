"""Explainable, advisory member identification from deposit text."""
import re
import unicodedata
from collections import Counter, defaultdict
from decimal import Decimal


def normalize(text):
    return unicodedata.normalize("NFKC", text or "").casefold()


def tokens(text):
    return set(re.findall(r"[^\W_]{3,}", normalize(text)))


def phones(text):
    return {m.group(1).replace(" ", "").replace("-", "") for m in re.finditer(
        r"(?<!\d)(?:\+?251|0)?[ -]?([79](?:[ -]?\d){8})(?!\d)", normalize(text)
    )}


def fingerprint(row):
    return row.bank_account_id, row.amount, " ".join(normalize(row.narrative).split())


class MemberIndex:
    def __init__(self, members, history):
        self.people = {m.id:m for m in members}
        self.number = defaultdict(set)
        self.phone = defaultdict(set)
        self.names = defaultdict(set)
        self.history = defaultdict(list)
        for member in self.people.values():
            self.number[normalize(member.member_number)].add(member.id)
            for phone in phones(member.phone):
                self.phone[phone].add(member.id)
            for token in tokens(member.full_name):
                self.names[token].add(member.id)
        for row in history:
            self.history[fingerprint(row)].append((row.statement_date, row.reconciled_to_id))

    def suggest(self, line):
        text = normalize(line.narrative)
        numbers = set(re.findall(r"(?<!\w)mem-\d+(?!\w)", text))
        ids = {i for n in numbers for i in self.number.get(n, ())}
        mobile = {i for n in phones(text) for i in self.phone.get(n, ())}
        counts = Counter(i for word in tokens(text) for i in self.names.get(word, ()))
        names = {i for i, count in counts.items() if count >= 2}
        known = [(d,i) for d,i in self.history.get(fingerprint(line), ()) if d < line.statement_date]
        past = {i for d,i in known}
        signals = ids | mobile | names | past
        if len(signals) > 1 or (numbers and (len(numbers) > 1 or not ids)):
            return None, Decimal(0), "AMBIGUOUS_IDENTITY"
        if ids:
            return self.people[next(iter(ids))], Decimal(95), "TIER_2_MEMBER_NUMBER"
        if mobile:
            return self.people[next(iter(mobile))], Decimal(90), "TIER_3_PHONE_NUMBER_IN_NARRATIVE"
        if names:
            return self.people[next(iter(names))], Decimal(75), "TIER_4_MEMBER_NAME_TOKEN_MATCH"
        if line.bank_account_id and len(tokens(text)) >= 3 and len({d for d,i in known}) >= 3:
            member = self.people.get(next(iter(past)))
            if member:
                return member, Decimal(70), "PRIOR_CONFIRMED_REMITTANCES"
        return None, Decimal(0), None
