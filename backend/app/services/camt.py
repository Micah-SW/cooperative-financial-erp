"""Convert the supported single-account credit-only camt.053 profile for shared validation."""
import csv
import io
import re
from decimal import Decimal
from xml.etree import ElementTree as ET

from app.core.exceptions import ValidationError


def credit_csv(content: bytes, account: str) -> bytes:
    if len(content) > 2_000_000:
        raise ValidationError("Maximum size is 2 MB.")
    try:
        text = content.decode("utf-8-sig")
        if "<!" in text or "\0" in text:
            raise ValidationError("Use XML without DTDs, entities, comments or CDATA.")
        root = ET.fromstring(text)
    except (UnicodeError, ET.ParseError, ValueError) as exc:
        raise ValidationError("Invalid UTF-8 XML statement.") from exc
    if not re.fullmatch(r"\{urn:iso:std:iso:20022:tech:xsd:camt\.053\.001\.\d{2}\}Document", root.tag):
        raise ValidationError("Expected a camt.053 statement.")
    ns = {"":root.tag[1:].split("}")[0]}

    def one(node, path):
        elements = node.findall(path, ns)
        if len(elements) != 1:
            raise ValidationError(f"Expected one {path} in statement.")
        return elements[0]

    def value(node, path):
        return (one(node,path).text or "").strip()

    def amount(node):
        amt = one(node,"Amt")
        if amt.get("Ccy") != "ETB" or not re.fullmatch(r"\d{1,13}(?:\.\d{1,2})?", amt.text or ""):
            raise ValidationError("Expected an ETB amount with at most two decimals.")
        return Decimal(amt.text)

    stmt = one(one(root,"BkToCstmrStmt"),"Stmt")
    ids = stmt.findall("Acct/Id/Othr/Id",ns) + stmt.findall("Acct/Id/IBAN",ns)
    if len(ids) != 1 or (ids[0].text or "").strip() != account:
        raise ValidationError("Statement account differs from the selected account.")
    if value(stmt,"Acct/Ccy") != "ETB":
        raise ValidationError("Select an ETB account statement.")
    balances = {}
    for row in stmt.findall("Bal",ns):
        code = value(row,"Tp/CdOrPrtry/Cd")
        if code in ("OPBD","CLBD"):
            sign = value(row,"CdtDbtInd")
            if sign not in ("CRDT","DBIT") or code in balances:
                raise ValidationError("Ambiguous statement balances.")
            balances[code] = amount(row) * (1 if sign=="CRDT" else -1)
    if len(balances) != 2:
        raise ValidationError("Opening and closing booked balances are required.")
    entries = stmt.findall("Ntry",ns)
    if not 1 <= len(entries) <= 2000:
        raise ValidationError("Supply 1 to 2,000 credit entries.")
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["date","reference","amount","narrative","balance"])
    running = balances["OPBD"]
    previous = ""
    for entry in entries:
        status = one(entry,"Sts")
        booked = value(status,"Cd") if len(status) else (status.text or "").strip()
        if (booked != "BOOK" or value(entry,"CdtDbtInd") != "CRDT"
                or any((x.text or "").strip() not in ("false","0") for x in entry.findall("RvslInd",ns))
                or len(entry.findall("NtryDtls/TxDtls",ns)) > 1):
            raise ValidationError("Only individual booked credits are supported. No reversals or grouped entries.")
        day = value(entry,"BookgDt/Dt")
        if day < previous:
            raise ValidationError("Use chronological booking dates.")
        previous = day
        ref = value(entry,"AcctSvcrRef") if entry.find("AcctSvcrRef",ns) is not None else value(entry,"NtryRef")
        if not ref or ref.upper() == "NOTPROVIDED":
            raise ValidationError("Each entry needs a bank reference.")
        notes = entry.findall("NtryDtls/TxDtls/RmtInf/Ustrd",ns) + entry.findall("AddtlNtryInf",ns)
        credit = amount(entry)
        running += credit
        writer.writerow([day,ref,str(credit)," ".join(x.text or "" for x in notes),f"{running:.2f}"])
    if running != balances["CLBD"]:
        raise ValidationError("Statement credits do not reconcile to closing balance.")
    return output.getvalue().encode("utf-8")
