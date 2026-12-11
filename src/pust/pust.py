# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

from lark import Lark, Transformer, Tree, v_args
from lark.indenter import PythonIndenter

parser = Lark.open(
    "pust.lark",
    rel_to=__file__,
    parser="lalr",
    postlex=PythonIndenter(),
    start="file_input",
)


def indent(text):
    return "\n".join("    " + line for line in text.split("\n"))


def find_variadic(tree):
    """Map function name -> number of fixed params, for every def that has *args."""
    result = {}
    for node in tree.iter_subtrees():
        if node.data == "funcdef":
            name, params = node.children[0].children[0], node.children[2]
            if params is None:
                continue
            kinds = [c.data for c in params.children if isinstance(c, Tree)]
            if "starparams" in kinds:
                result[str(name)] = len(kinds) - 1
    return result


def check():
    raise NotImplementedError


RUST_CMP = {"<": "<", ">": ">", "==": "==", ">=": ">=", "<=": "<=", "!=": "!="}


class helpersMixin:
    def chain(self, *c, mode=0):
        if mode == 0:
            try:
                result = c[0]
                for i in range(1, len(c), 2):
                    result = f"{result} {c[i]} {c[i + 1]}"
                return result
            except IndexError:
                result = c[0]
                for i in range(1, len(c)):
                    result = f"{result} {c[i]}"
                return result
        elif mode == 1:
            result = c[0]
            for i in range(1, len(c)):
                result = f"{result}, {c[i]}"
            return result
        elif mode == 2:
            result = c[0]
            for i in range(1, len(c)):
                if c[i] == None:
                    continue
                result = f"{result}, {c[i]}"
            return result

    def notimp(self, msg):
        raise NotImplementedError(msg)


@v_args(inline=True)
class assignmentMixin(Transformer):
    def annassign(self, target, type_, val):
        if val is None:
            return f"let mut {target}: {type_};"
        return f"let mut {target}: {type_} = {val};"

    def assign_stmt(self, s):
        return s

    def assign(self, *c):
        *target, val = c
        return "\n".join(f"{h} = {val};" for h in target)


@v_args(inline=True)
class fileandSuiteMixin(Transformer):
    def file_input(self, *s):
        return "\n".join(map(str, s))

    def suite(self, *stmts):
        return "\n".join(map(str, stmts))


@v_args(inline=True)
class identifierLandLiteralMixin(Transformer):
    def var(self, n):
        return n

    def name(self, n):
        return str(n)

    def number(self, n):
        return str(n)

    def string(self, string):
        return string

    def getitem(self, name, index):
        return f"{name}[{index}]"

    def ref_type(self, t):
        return f"&{t}"

    def ref_mut_type(self, t):
        return f"&mut {t}"

    def ptr_mut_type(self, t):
        return f"*mut {t}"

    def ptr_const_type(self, t):
        return f"*const {t}"

    def ref_lt_type(self, lt, t):
        return f"&{lt} {t}"

    def ref_lt_mut_type(self, lt, t):
        return f"&{lt} mut {t}"

    def list(self, *items):
        return "[" + ", ".join(map(str, items)) + "]"


@v_args(inline=True)
class arithmeticMixin(helpersMixin, Transformer):
    def arith_expr(self, *c):
        return f"({self.chain(*c)})"

    def term(self, *c):
        return f"({self.chain(*c)})"

    def shift_expr(self, *c):
        return f"({self.chain(*c)})"

    def power(self, val, val2):
        self.notimp("\n' ** ' ( power )\n has no direct equivalent")


@v_args(inline=True)
class bitwiseMixin(Transformer):
    def or_expr(self, val, val2):
        return f"{val} | {val2}"

    def and_expr(self, val, val2):
        return f"{val} & {val2}"

    def xor_expr(self, val, val2):
        return f"{val} ^ {val2}"


@v_args(inline=True)
class logicMixin(Transformer):
    def not_test(self, val):
        return f"!{val}"

    def and_test(self, val, val2):
        return f"{val} && {val2}"

    def or_test(self, val, val2):
        return f"{val} || {val2}"


@v_args(inline=True)
class comparisonMixin(helpersMixin, Transformer):
    def comp_op(self, *ops):
        op = " ".join(map(str, ops))
        if op not in RUST_CMP:
            self.notimp(f"'{op}' has no Rust equivalent")
        return RUST_CMP[op]

    def comparison(self, first, *rest):
        parts, left = [], first
        for i in range(0, len(rest), 2):
            op, right = rest[i], rest[i + 1]
            parts.append(f"{left} {op} {right}")
            left = right
        if len(parts) == 1:
            return parts[0]
        return " && ".join(f"({p})" for p in parts)


@v_args(inline=True)
class controlFlowMixin(Transformer):
    def elif_(self, condition, body):
        return f" else if {condition} {{\n{indent(body)}\n}}"

    def elifs(self, *branches):
        return "".join(branches)

    def if_stmt(self, condition, body, elifs, else_body=None):
        out = f"if {condition} {{\n{indent(body)}\n}}{elifs}"
        if else_body is not None:
            out += f" else {{\n{indent(else_body)}\n}}"
        return out

    def loop_stmt(self, body):
        return f"loop {{\n{indent(body)}\n}}"


@v_args(inline=True)
class functionMixin(helpersMixin, Transformer):
    def __init__(self, variadic=None) -> None:
        super().__init__()
        self.variadic = variadic or {}

    def funcdef(self, name, generics, params, ret, body):
        r = f" -> {ret}" if ret else ""
        return f"fn {name}{generics or ''}({params or ''}){r} {{\n{indent(body)}\n}}"

    def generics(self, *lifetimes):
        return "<" + ", ".join(map(str, lifetimes)) + ">"

    def typedparam(self, *c):
        if len(c) == 2:
            return f"{c[0]}:{c[1]}"

    def parameters(self, *c):
        return self.chain(*c, mode=2)

    def starparam(self, param):
        name, type_ = param.split(":", 1)
        return f"{name}: &[{type_.strip()}]"

    def starparams(self, star, post):
        return star

    def poststarparams(self, *c):
        if any(x is not None for x in c):
            self.notimp("parameters after *args are not supported")

    def arguments(self, *c):
        return list(c)

    def funccall(self, name, args=None):
        args = args or []
        fixed = self.variadic.get(str(name))
        if fixed is not None:
            rest = ", ".join(map(str, args[fixed:]))
            args = args[:fixed] + [f"&[{rest}]"]
        return f"{name}({', '.join(map(str, args))})"

    def expr_stmt(self, val):
        return f"{val};"

    def return_stmt(self, returnval):
        return f"return {returnval};"


@v_args(inline=True)
class macroMixin(Transformer):
    def macrocall(self, name, args=None):
        return f"{name}!({', '.join(map(str, args or []))})"


class fallbackMixin:
    def __init__(self) -> None:
        super().__init__()
        self.missings = {}

    def __default__(self, data, children, meta):
        self.missings.setdefault(str(data), getattr(meta, "line", "?"))
        return Tree(data, children, meta)


@v_args(inline=True)
class Pust(
    assignmentMixin,
    fileandSuiteMixin,
    identifierLandLiteralMixin,
    arithmeticMixin,
    bitwiseMixin,
    logicMixin,
    comparisonMixin,
    controlFlowMixin,
    functionMixin,
    macroMixin,
    fallbackMixin,
    Transformer,
):
    def __init__(self, variadic=None) -> None:
        super().__init__()
        self.variadic = variadic or {}


def main():
    import sys

    if len(sys.argv) < 2:
        print("OUT?")
        sys.exit(1)
    else:
        with open(sys.argv[1], encoding="utf-8", mode="r") as f:
            code = f.read()
        if not code.endswith("\n"):
            code += "\n"
        tree = parser.parse(code)
        p = Pust(variadic=find_variadic(tree))
        print(p.transform(tree))
        if p.missings:
            print(f"unknowns: {p.missings}", file=sys.stderr)


if __name__ == "__main__":
    main()
