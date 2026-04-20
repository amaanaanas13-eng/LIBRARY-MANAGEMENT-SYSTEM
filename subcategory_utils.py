"""
Normalization and display standardization for categories and subcategories.
Used by Flask admin routes and cleanup scripts.
"""
import re

# Substrings to strip (case-insensitive), typically suffix noise
_NEW_SUFFIX = re.compile(r"\s*\(\s*new\s*\)\s*$", re.IGNORECASE)
_TRAIL_OPEN_PAREN = re.compile(r"\s*\(\s*new\s*$", re.IGNORECASE)

# Whole-word typo fixes (applied before casing)
_WORD_FIXES = (
    (re.compile(r"\bPRINICPLES\b", re.IGNORECASE), "Principles"),
    (re.compile(r"\bPRINICIPLE\b", re.IGNORECASE), "Principle"),
)

# Incomplete / truncated labels → full phrase (substring, case-insensitive)
_PHRASE_FIXES = (
    (re.compile(r"PRINICPLES\s+OF\s+BUSINESS\s+DE\b", re.IGNORECASE), "Principles of Business Decision Making"),
    (re.compile(r"PRINCIPLES\s+OF\s+BUSINESS\s+DE\b", re.IGNORECASE), "Principles of Business Decision Making"),
    (re.compile(r"CORPORATE\s+ACCOUNTING\s*\(\s*NEW\s*$", re.IGNORECASE), "Corporate Accounting"),
    (re.compile(r"FINANCIAL\s+ACCOUNTING\s*\(\s*NEW\s*$", re.IGNORECASE), "Financial Accounting"),
    (re.compile(r"MARKETING\s+MANAGEMENT\s*\(\s*NEW\s*$", re.IGNORECASE), "Marketing Management"),
)

# Restored tails (legacy rows stored with VARCHAR(25) truncation)
_TAIL_FIXES = (
    (re.compile(r"Purchasing/Materials Mana$", re.IGNORECASE), "Purchasing/Materials Management"),
    (re.compile(r"Human Resources Managemen$", re.IGNORECASE), "Human Resources Management"),
    (re.compile(r"Methodology Of Business S$", re.IGNORECASE), "Methodology of Business Studies"),
    (re.compile(r"Business Policy And Strat$", re.IGNORECASE), "Business Policy and Strategic Management"),
    (re.compile(r"Management Information Sy$", re.IGNORECASE), "Management Information Systems"),
    (re.compile(r"Micro Economics & Macro E$", re.IGNORECASE), "Micro Economics and Macro Economics"),
    (re.compile(r"Global Economy And Busine$", re.IGNORECASE), "Global Economy and Business Environment"),
    (re.compile(r"Indian/International Fina$", re.IGNORECASE), "Indian/International Financial Management"),
    (re.compile(r"Security Analysis And Por$", re.IGNORECASE), "Security Analysis and Portfolio Management"),
    (re.compile(r"International Financial S$", re.IGNORECASE), "International Financial System"),
    (re.compile(r"Educational/Social Resear$", re.IGNORECASE), "Educational/Social Research"),
    (re.compile(r"Product Policy And Brand$", re.IGNORECASE), "Product Policy and Brand Management"),
    (re.compile(r"Corporate Accounting \(NEW$", re.IGNORECASE), "Corporate Accounting"),
    (re.compile(r"Goods And Services Tax \(G$", re.IGNORECASE), "Goods and Services Tax (GST)"),
    (re.compile(r"Goods and Services Tax GST$", re.IGNORECASE), "Goods and Services Tax (GST)"),
    (re.compile(r"Labour Laws And Industria$", re.IGNORECASE), "Labour Laws and Industrial Laws"),
    (re.compile(r"Intellectual Property And$", re.IGNORECASE), "Intellectual Property and Other Law"),
    (re.compile(r"Business And Corporate La$", re.IGNORECASE), "Business and Corporate Laws"),
    (re.compile(r"Customs Law And Foreign T$", re.IGNORECASE), "Customs Law and Foreign Trade Management"),
    (re.compile(r"Financial Accounting \(NEW$", re.IGNORECASE), "Financial Accounting"),
    (re.compile(r"Marketing Management \(NEW$", re.IGNORECASE), "Marketing Management"),
)

_SMALL_WORDS = frozenset(
    "a an the and but or nor for on at to by of in vs per via as if".split()
)

# Do not treat these as acronyms when they appear in all caps (3-letter noise)
_ACRONYM_STOPWORDS = frozenset({"TAX", "LAW", "FEE", "ACT", "NET"})


def normalize_subject_key(name: str) -> str:
    """
    Key for duplicate detection within the same category: lowercase, trimmed,
    collapsed spaces, (NEW) suffix removed, light typo normalization.
    """
    if not name:
        return ""
    s = str(name).strip()
    s = _NEW_SUFFIX.sub("", s)
    s = _TRAIL_OPEN_PAREN.sub("", s)
    s = s.strip()
    for rx, repl in _WORD_FIXES:
        s = rx.sub(repl.lower(), s)
    s = re.sub(r"\s+", " ", s)
    return s.lower()


def _apply_phrase_fixes(s: str) -> str:
    out = s
    for rx, repl in _PHRASE_FIXES:
        out = rx.sub(repl, out)
    return out


def _title_case_words(segment: str) -> str:
    words = segment.strip().split()
    if not words:
        return ""
    out = []
    last = len(words) - 1
    for i, w in enumerate(words):
        bare = re.sub(r"^[\(\[\{]+|[\)\]\}]+$", "", w)
        lw = bare.lower()
        # First and last tokens: always sentence-style cap (avoids "THE", "LAW", "INDIA" stuck as acronyms)
        if i == 0 or i == last:
            if w.startswith("(") and w.endswith(")") and len(w) > 2:
                inner = w[1:-1]
                inner_cased = (
                    inner.upper()
                    if len(inner) <= 4 and inner.isalpha()
                    else (inner[:1].upper() + inner[1:].lower())
                )
                out.append(f"({inner_cased})")
            else:
                out.append(w[:1].upper() + w[1:].lower() if w else w)
            continue
        if lw in _SMALL_WORDS:
            out.append(w.lower())
            continue
        if (
            bare.isupper()
            and len(bare) <= 3
            and bare.isalpha()
            and bare not in _ACRONYM_STOPWORDS
        ):
            out.append(bare.upper())
            continue
        out.append(w[:1].upper() + w[1:].lower() if w else w)
    return " ".join(out)


def _title_case_segments(s: str) -> str:
    parts = s.split("/")
    seg_out = []
    for p in parts:
        t = p.strip()
        if not t:
            continue
        seg_out.append(_title_case_words(t))
    return "/".join(seg_out) if len(seg_out) > 1 else (seg_out[0] if seg_out else s.strip())


def _broad_replacement(cat_name: str, standardized: str) -> str:
    """Replace overly broad subject names that mirror the parent category."""
    if not cat_name or not standardized:
        return standardized
    cat_l = cat_name.strip().lower()
    sub_l = standardized.strip().lower()
    pairs = [
        ("management", "management", "General Management"),
        ("accounting", "accounting", "General Accounting"),
        ("economics", "economics", "General Economics"),
        ("marketing", "marketing", "General Marketing"),
        ("mathematics", "mathematics", "General Mathematics"),
        ("finance", "finance", "General Finance"),
        ("literature", "hindi", "Hindi Literature"),
    ]
    for cat_key, sub_key, repl in pairs:
        if cat_key in cat_l and sub_l == sub_key:
            return repl
    return standardized


def standardize_subject_display(name: str, cat_name: str | None = None) -> str:
    """
    Trim, remove (NEW), fix known typos/phrases, title-case, avoid broad-only labels.
    """
    if not name:
        return ""
    s = str(name).strip()
    s = _NEW_SUFFIX.sub("", s)
    s = _TRAIL_OPEN_PAREN.sub("", s)
    s = s.strip()
    s = _apply_phrase_fixes(s)
    for rx, repl in _WORD_FIXES:
        s = rx.sub(repl, s)
    s = re.sub(r"\s+", " ", s).strip()
    if not s:
        return ""
    for rx, repl in _TAIL_FIXES:
        s = rx.sub(repl, s)
    s = _title_case_segments(s)
    if cat_name:
        s = _broad_replacement(cat_name, s)
    return s


def normalize_category_key(name: str) -> str:
    if not name:
        return ""
    s = str(name).strip()
    s = _NEW_SUFFIX.sub("", s)
    s = re.sub(r"\s+", " ", s)
    return s.lower()


def standardize_category_display(name: str) -> str:
    if not name:
        return ""
    s = str(name).strip()
    s = _NEW_SUFFIX.sub("", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s.title() if s else ""
