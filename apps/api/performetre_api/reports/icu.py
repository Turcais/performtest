"""
Küçük ICU MessageFormat yorumlayıcısı — web'deki next-intl ile aynı söz dizimi, raporun ihtiyacı kadar:

- `{ad}` argüman, `{n, plural, =0 {…} one {…} other {…}}` (CLDR tamsayı kuralları, 7 dil), `#` sayıyla değişir,
- `{x, select, a {…} other {…}}`,
- kesme işareti ICU'daki gibi: `''` → `'`; `'{`…`}'` alıntılanmış metin; başka yerde `'` olduğu gibi kalır
  (Türkçedeki "cm'den", "Belçika'da" bozulmadan durur).

`html=True` ile argüman değerleri HTML'e kaçırılır, iletinin kendi metni (depodaki çeviri dosyası ya da text_service.check'ten geçmiş düzeltme) olduğu gibi kalır; böylece iletide `<b>` gibi küçük biçimlendirme kullanılabilir.
"""
from __future__ import annotations

import html as _html
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Callable, Union


class MessageSyntaxError(ValueError):
    pass


@dataclass(frozen=True)
class Arg:
    name: str


@dataclass(frozen=True)
class Pound:
    pass


@dataclass(frozen=True)
class Choice:
    name: str
    kind: str  # "plural" | "select"
    options: tuple[tuple[str, tuple["Node", ...]], ...]


Node = Union[str, Arg, Pound, Choice]


class _Parser:
    def __init__(self, src: str):
        self.s = src
        self.i = 0

    def parse(self) -> tuple[Node, ...]:
        nodes = self._nodes(in_plural=False, top=True)
        if self.i != len(self.s):
            raise MessageSyntaxError(f"fazla '}}' ({self.i}): {self.s!r}")
        return nodes

    def _nodes(self, in_plural: bool, top: bool = False) -> tuple[Node, ...]:
        out: list[Node] = []
        buf: list[str] = []

        def flush():
            if buf:
                out.append("".join(buf))
                buf.clear()

        s = self.s
        while self.i < len(s):
            ch = s[self.i]
            if ch == "'":
                nxt = s[self.i + 1] if self.i + 1 < len(s) else ""
                if nxt == "'":
                    buf.append("'")
                    self.i += 2
                elif nxt in "{}" or (in_plural and nxt == "#"):
                    end = s.find("'", self.i + 1)
                    if end < 0:
                        raise MessageSyntaxError(f"kapanmayan alıntı: {s!r}")
                    buf.append(s[self.i + 1:end])
                    self.i = end + 1
                else:
                    buf.append("'")
                    self.i += 1
            elif ch == "{":
                flush()
                out.append(self._placeholder())
            elif ch == "}":
                if top:
                    raise MessageSyntaxError(f"fazla '}}' ({self.i}): {s!r}")
                break
            elif ch == "#" and in_plural:
                flush()
                out.append(Pound())
                self.i += 1
            else:
                buf.append(ch)
                self.i += 1
        flush()
        return tuple(out)

    def _ws(self):
        while self.i < len(self.s) and self.s[self.i].isspace():
            self.i += 1

    def _word(self) -> str:
        self._ws()
        j = self.i
        while self.i < len(self.s) and (self.s[self.i].isalnum() or self.s[self.i] in "_=-"):
            self.i += 1
        if j == self.i:
            raise MessageSyntaxError(f"ad bekleniyordu ({self.i}): {self.s!r}")
        return self.s[j:self.i]

    def _expect(self, ch: str):
        self._ws()
        if self.i >= len(self.s) or self.s[self.i] != ch:
            raise MessageSyntaxError(f"'{ch}' bekleniyordu ({self.i}): {self.s!r}")
        self.i += 1

    def _placeholder(self) -> Node:
        self._expect("{")
        name = self._word()
        self._ws()
        if self.s[self.i:self.i + 1] == "}":
            self.i += 1
            return Arg(name)
        self._expect(",")
        kind = self._word()
        if kind not in ("plural", "select"):
            raise MessageSyntaxError(f"desteklenmeyen tür {kind!r}: {self.s!r}")
        self._expect(",")
        options: list[tuple[str, tuple[Node, ...]]] = []
        while True:
            self._ws()
            if self.s[self.i:self.i + 1] == "}":
                self.i += 1
                break
            key = self._word()
            self._expect("{")
            body = self._nodes(in_plural=kind == "plural")
            self._expect("}")
            options.append((key, body))
        if not any(k == "other" for k, _ in options):
            raise MessageSyntaxError(f"'other' seçeneği yok: {self.s!r}")
        return Choice(name, kind, tuple(options))


@lru_cache(maxsize=4096)
def parse(message: str) -> tuple[Node, ...]:
    return _Parser(message).parse()


def arguments(message: str) -> set[str]:
    """İletinin kullandığı bütün argüman adları (iç içe olanlar dahil)."""
    names: set[str] = set()

    def walk(nodes):
        for n in nodes:
            if isinstance(n, Arg):
                names.add(n.name)
            elif isinstance(n, Choice):
                names.add(n.name)
                for _, body in n.options:
                    walk(body)

    walk(parse(message))
    return names


# ── CLDR çoğul kuralları (tamsayı; raporda kesirli sayıyla çoğul yok) ────────


def plural_category(locale: str, n: int | float) -> str:
    if isinstance(n, float) and not n.is_integer():
        return "other" if locale not in ("fr", "pt") else ("one" if 0 <= n < 2 else "other")
    i = abs(int(n))
    if locale in ("tr", "en", "de", "es", "it"):
        if i == 1:
            return "one"
        if locale == "es" and i != 0 and i % 1_000_000 == 0:
            return "many"
        return "other"
    if locale == "fr":
        if i in (0, 1):
            return "one"
        if i != 0 and i % 1_000_000 == 0:
            return "many"
        return "other"
    if locale == "ru":
        if i % 10 == 1 and i % 100 != 11:
            return "one"
        if 2 <= i % 10 <= 4 and not 12 <= i % 100 <= 14:
            return "few"
        return "many"
    if locale == "ar":
        if i == 0:
            return "zero"
        if i == 1:
            return "one"
        if i == 2:
            return "two"
        if 3 <= i % 100 <= 10:
            return "few"
        if 11 <= i % 100 <= 99:
            return "many"
        return "other"
    return "other"


PLURAL_CATEGORIES = {
    "tr": ("one", "other"), "en": ("one", "other"), "de": ("one", "other"), "es": ("one", "many", "other"),
    "fr": ("one", "many", "other"), "ru": ("one", "few", "many", "other"),
    "ar": ("zero", "one", "two", "few", "many", "other"),
}


def format_message(
    message: str,
    args: dict[str, Any],
    locale: str,
    *,
    html: bool = False,
    number: Callable[[Any], str] = str,
) -> str:
    """İletiyi biçimler. Eksik argüman hata verir (sessizce boş yazılmaz)."""

    def esc(x: str) -> str:
        return _html.escape(x) if html else x

    def render(nodes, pound: str | None) -> str:
        out: list[str] = []
        for n in nodes:
            if isinstance(n, str):
                out.append(n)
            elif isinstance(n, Pound):
                out.append(esc(pound or ""))
            elif isinstance(n, Arg):
                if n.name not in args:
                    raise KeyError(f"argüman yok: {n.name} ({message!r})")
                v = args[n.name]
                out.append(esc(number(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v)))
            else:
                if n.name not in args:
                    raise KeyError(f"argüman yok: {n.name} ({message!r})")
                v = args[n.name]
                opts = dict(n.options)
                if n.kind == "plural":
                    exact = f"={int(v)}" if float(v).is_integer() else None
                    body = opts.get(exact) if exact in opts else opts.get(plural_category(locale, v), opts["other"])
                    out.append(render(body, number(v)))
                else:
                    key = str(v).lower() if isinstance(v, bool) else str(v)
                    out.append(render(opts.get(key, opts["other"]), pound))
        return "".join(out)

    return render(parse(message), None)
