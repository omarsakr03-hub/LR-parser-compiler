import os
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import ply.lex as lex
import ply.yacc as yacc
import json
import re

errors = []
parse_steps = []
temp_count = 0
symbol_table = {}
stack_sim = []
input_tokens = []
input_lines = []
annotated_ast = {}
abstract_ast = {}

tokens = (
    'INT', 'FLOAT', 'STRING', 'BOOLEAN', 'WHILE', 'TRUE', 'FALSE', 'STRING_LITERAL',
    'NUM', 'ID', 'RELOP', 'ASSIGN', 'ADDOP', 'MULOP', 'AND', 'OR',
    'LPAREN', 'RPAREN', 'LBRACE', 'RBRACE', 'SEMICOLON'
)

t_LPAREN = r'\('
t_RPAREN = r'\)'
t_LBRACE = r'\{'
t_RBRACE = r'\}'
t_SEMICOLON = r';'
t_ASSIGN = r'='
t_ADDOP = r'[+-]'
t_MULOP = r'[*/^]'
t_RELOP = r'(==|<=|>=|!=|<|>)'
t_AND = r'&&'
t_OR = r'\|\|'
t_ignore = ' \t'

def t_SINGLE_LINE_COMMENT(t):
    r'//.*'
    pass

def t_MULTI_LINE_COMMENT(t):
    r'/\*[^*]*\*+(?:[^/*][^*]*\*+)*/'
    t.lexer.lineno += t.value.count('\n')
    pass

def t_INT(t): r'int'; return t
def t_FLOAT(t): r'float'; return t
def t_STRING(t): r'String'; return t
def t_BOOLEAN(t): r'boolean'; return t
def t_WHILE(t): r'while'; return t
def t_TRUE(t): r'true'; return t
def t_FALSE(t): r'false'; return t
def t_STRING_LITERAL(t): r'"[^"\\]*"'; return t
def t_NUM(t): r'\d+'; t.value = int(t.value); return t
def t_ID(t): r'[a-zA-Z_]\w*'; return t
def t_newline(t): r'\n+'; t.lexer.lineno += len(t.value)
def t_error(t): errors.append(f'Illegal character {t.value[0]} at line {t.lexer.lineno}'); t.lexer.skip(1)

lexer = lex.lex()

def trace(lhs, rhs):
    if hasattr(parser, 'symstack'):
        symbolic_stack = [str(s) for s in parser.symstack if isinstance(s, str)]
        pos = lexer.lexdata[:lexer.lexpos].count('\n')
        current_input = input_lines[pos].strip() if pos < len(input_lines) else ''
        stack_sim.append("$end " + ' '.join(symbolic_stack))
        input_tokens.append(current_input)
        parse_steps.append((lhs, rhs))

def p_system(p):
    'system : decl_list stmt_list'
    trace("system", "decl_list stmt_list")
    p[0] = {'System': {'DeclList': p[1], 'StmtList': p[2]}}
    global annotated_ast, abstract_ast
    annotated_ast = p[0]

    def strip(node):
        if isinstance(node, list):
            return [strip(n) for n in node]
        if isinstance(node, dict):
            return {k: strip(v) for k, v in node.items() if k != 'type'}
        return node

    abstract_ast = strip(p[0])

def p_decl_list_recursive(p): 'decl_list : declaration decl_list'; trace("decl_list", "declaration decl_list"); p[0] = [p[1]] + p[2]
def p_decl_list_empty(p): 'decl_list :'; trace("decl_list", 'e'); p[0] = []
def p_declaration_assign(p):
    'declaration : dtype ID ASSIGN expr SEMICOLON'
    trace("declaration", "dtype ID ASSIGN expr SEMICOLON")
    if p[2] in symbol_table:
        errors.append(f'Redeclared variable "{p[2]}" at line {p.lineno(2)}')
    else:
        symbol_table[p[2]] = p[1]
    p[0] = {'DeclarationAssign': {'var': p[2], 'expr': p[4], 'type': p[1]}}
def p_declaration_simple(p):
    'declaration : dtype ID SEMICOLON'
    trace("declaration", "dtype ID SEMICOLON")
    if p[2] in symbol_table:
        errors.append(f'Redeclared variable "{p[2]}" at line {p.lineno(2)}')
    else:
        symbol_table[p[2]] = p[1]
    p[0] = {'Declaration': {'var': p[2], 'type': p[1]}}
def p_dtype_int(p): 'dtype : INT'; trace("dtype", "int"); p[0] = 'int'
def p_dtype_float(p): 'dtype : FLOAT'; trace("dtype", "float"); p[0] = 'float'
def p_dtype_string(p): 'dtype : STRING'; trace("dtype", "String"); p[0] = 'String'
def p_dtype_boolean(p): 'dtype : BOOLEAN'; trace("dtype", "boolean"); p[0] = 'boolean'
def p_stmt_list_recursive(p): 'stmt_list : stmt stmt_list'; trace("stmt_list", "stmt stmt_list"); p[0] = [p[1]] + p[2]
def p_stmt_list_empty(p): 'stmt_list :'; trace("stmt_list", 'e'); p[0] = []
def p_stmt_assign(p): 'stmt : ID ASSIGN expr SEMICOLON'; trace("stmt", "ID ASSIGN expr SEMICOLON"); p[0] = {'Assignment': {'var': p[1], 'expr': p[3]}}
def p_stmt_while(p): 'stmt : WHILE LPAREN bool_expr RPAREN LBRACE stmt_list RBRACE'; trace("stmt", "WHILE ( bool_expr ) { stmt_list }"); p[0] = {'While': {'cond': p[3], 'body': p[6]}}
def p_bool_expr_base(p): 'bool_expr : comparator'; trace("bool_expr", "comparator"); p[0] = p[1]
def p_bool_expr_and(p): 'bool_expr : bool_expr AND bool_expr'; trace("bool_expr", "bool_expr AND bool_expr"); p[0] = {'And': {'left': p[1], 'right': p[3]}}
def p_bool_expr_or(p): 'bool_expr : bool_expr OR bool_expr'; trace("bool_expr", "bool_expr OR bool_expr"); p[0] = {'Or': {'left': p[1], 'right': p[3]}}
def p_comparator(p): 'comparator : expr comp_chain'; trace("comparator", "expr comp_chain"); p[0] = {'Comparator': {'left': p[1], 'comparisons': p[2]}}
def p_comp_chain_recursive(p): 'comp_chain : RELOP expr comp_chain'; trace("comp_chain", "RELOP expr comp_chain"); p[0] = [{'op': p[1], 'right': p[2]}] + p[3]
def p_comp_chain_empty(p): 'comp_chain :'; trace("comp_chain", 'e'); p[0] = []
def p_expr_add(p): 'expr : expr ADDOP term'; trace("expr", f"expr {p[2]} term"); p[0] = {'BinOp': {'left': p[1], 'op': p[2], 'right': p[3]}, 'type': p[1]['type']}
def p_expr_mul(p): 'expr : expr MULOP term'; trace("expr", f"expr {p[2]} term"); p[0] = {'BinOp': {'left': p[1], 'op': p[2], 'right': p[3]}, 'type': p[1]['type']}
def p_expr_term(p): 'expr : term'; trace("expr", "term"); p[0] = p[1]
def p_term_id(p):
    'term : ID'
    trace("term", "ID")
    if p[1] not in symbol_table:
        errors.append(f'Undeclared variable "{p[1]}" at line {p.lineno(1)}')
    p[0] = {'Var': p[1], 'type': symbol_table.get(p[1], 'undefined')}
def p_term_num(p): 'term : NUM'; trace("term", "NUM"); p[0] = {'Num': p[1], 'type': 'int'}
def p_term_str(p): 'term : STRING_LITERAL'; trace("term", "STRING_LITERAL"); p[0] = {'String': p[1], 'type': 'String'}
def p_term_true(p): 'term : TRUE'; trace("term", "TRUE"); p[0] = {'Bool': True, 'type': 'boolean'}
def p_term_false(p): 'term : FALSE'; trace("term", "FALSE"); p[0] = {'Bool': False, 'type': 'boolean'}
def p_term_group(p): 'term : LPAREN expr RPAREN'; trace("term", "( expr )"); p[0] = p[2]
def p_error(p): errors.append(f'syntax error at "{p.value}" on line {p.lineno}') if p else errors.append('unexpected EOF')

parser = yacc.yacc(start='system')

def new_temp(): global temp_count; temp_count += 1; return f't{temp_count}'

def semantic_check():
    declared = set()
    for var, dtype in symbol_table.items():
        if var in declared:
            errors.append(f'Redeclared variable "{var}"')
        else:
            declared.add(var)

def check_expr_types(node):
    if isinstance(node, dict):
        if 'BinOp' in node:
            left_type = check_expr_types(node['BinOp']['left'])
            right_type = check_expr_types(node['BinOp']['right'])
            if left_type != right_type:
                errors.append(f"Type mismatch: {left_type} vs {right_type}")
            return left_type
        elif 'Var' in node:
            return node.get('type', 'undefined')
        elif 'Num' in node:
            return 'int'
        elif 'String' in node:
            return 'String'
        elif 'Bool' in node:
            return 'boolean'
        elif 'Comparator' in node:
            return check_expr_types(node['Comparator']['left'])
        elif 'And' in node or 'Or' in node:
            left_key = 'And' if 'And' in node else 'Or'
            lt = check_expr_types(node[left_key]['left'])
            rt = check_expr_types(node[left_key]['right'])
            if lt != 'boolean' or rt != 'boolean':
                errors.append("Logical operation requires boolean operands")
            return 'boolean'
    return 'undefined'

def fold_constants(tac):
    const_pattern = re.compile(r"(t\d+) = (\d+) ([+\-*/^><=]|==|!=|<=|>=) (\d+)")
    optimized = []
    consts = {}
    for line in tac:
        m = const_pattern.match(line)
        if m:
            t, a, op, b = m.groups()
            a, b = int(a), int(b)
            result = {
                '+': a + b,
                '-': a - b,
                '*': a * b,
                '/': a // b if b != 0 else 0,
                '^': a ^ b,
                '>': 1 if a > b else 0,
                '<': 1 if a < b else 0,
                '==': 1 if a == b else 0,
                '!=': 1 if a != b else 0,
                '<=': 1 if a <= b else 0,
                '>=': 1 if a >= b else 0
            }[op]
            consts[t] = result
            optimized.append(f"{t} = {result}  // folded")
        else:
            optimized.append(line)

    return optimized

def generate_tac(node):
    tac = []
    if 'System' in node:
        for decl in node['System']['DeclList']: tac.append(f"// {decl}")
        for stmt in node['System']['StmtList']: tac += generate_tac(stmt)
    elif 'Assignment' in node:
        code, res = generate_expr_tac(node['Assignment']['expr'])
        tac += code + [f"{node['Assignment']['var']} = {res}"]
    elif 'While' in node:
        start = f"L{len(tac)}"
        cond_code, cond_res = generate_cond_tac(node['While']['cond'])
        end = f"L{len(tac)+2}"
        tac += [f"{start}:"] + cond_code + [f"if not {cond_res} goto {end}"]
        for s in node['While']['body']: tac += generate_tac(s)
        tac += [f"goto {start}", f"{end}:"]
    return tac

def generate_expr_tac(node):
    if 'Num' in node: return [], str(node['Num'])
    if 'Var' in node: return [], node['Var']
    if 'String' in node: return [], node['String']
    if 'Bool' in node: return [], str(node['Bool']).lower()
    if 'BinOp' in node:
        c1, l = generate_expr_tac(node['BinOp']['left'])
        c2, r = generate_expr_tac(node['BinOp']['right'])
        t = new_temp()
        return c1 + c2 + [f"{t} = {l} {node['BinOp']['op']} {r}"], t
    return [], 'UNKNOWN'

def generate_cond_tac(node):
    if 'Comparator' in node:
        code, l = generate_expr_tac(node['Comparator']['left'])
        for comp in node['Comparator']['comparisons']:
            cr, r = generate_expr_tac(comp['right'])
            t = new_temp()
            code += cr + [f"{t} = {l} {comp['op']} {r}"]
            l = t
        return code, l
    elif 'And' in node:
        c1, l1 = generate_cond_tac(node['And']['left'])
        c2, l2 = generate_cond_tac(node['And']['right'])
        t = new_temp()
        return c1 + c2 + [f"{t} = {l1} && {l2}"], t
    elif 'Or' in node:
        c1, l1 = generate_cond_tac(node['Or']['left'])
        c2, l2 = generate_cond_tac(node['Or']['right'])
        t = new_temp()
        return c1 + c2 + [f"{t} = {l1} || {l2}"], t
    return [], 'UNKNOWN'

def generate_assembly(node):
    asm_code = []
    used_vars = set()

    def emit_line(line):
        asm_code.append(line)

    def gather_vars(n):
        if isinstance(n, dict):
            for key, val in n.items():
                if key == 'Var':
                    used_vars.add(val)
                elif isinstance(val, (dict, list)):
                    gather_vars(val)
        elif isinstance(n, list):
            for item in n:
                gather_vars(item)

    def gen_expr(n):
        if 'Num' in n:
            return [], str(n['Num'])
        if 'Var' in n:
            used_vars.add(n['Var'])
            return [], n['Var']
        if 'Bool' in n:
            return [], '1' if n['Bool'] else '0'
        if 'BinOp' in n:
            c1, l = gen_expr(n['BinOp']['left'])
            c2, r = gen_expr(n['BinOp']['right'])
            t = new_temp()
            used_vars.add(t)
            op = n['BinOp']['op']
            inst = {
                '+': 'ADD',
                '-': 'SUB',
                '*': 'MUL',
                '/': 'DIV',
                '^': 'XOR'
            }.get(op, 'NOP')
            return (
                c1 + c2 + [
                    f"MOV AX, {l}",
                    f"MOV BX, {r}",
                    f"{inst} AX, BX",
                    f"MOV {t}, AX"
                ], t
            )
        return [], 'UNKNOWN'

    def gen_cond(n, false_lbl):
        cond = []
        if 'Comparator' in n:
            code, l = gen_expr(n['Comparator']['left'])
            for comp in n['Comparator']['comparisons']:
                cr, r = gen_expr(comp['right'])
                jmp = {
                    '==': 'JNE',
                    '!=': 'JE',
                    '>': 'JLE',
                    '<': 'JGE',
                    '>=': 'JL',
                    '<=': 'JG'
                }.get(comp['op'], 'JNE')
                cond += code + cr + [
                    f"MOV AX, {l}",
                    f"CMP AX, {r}",
                    f"{jmp} {false_lbl}"
                ]
                l = r
            return cond
        if 'And' in n:
            mid_lbl = f"L{new_temp()}"
            left = gen_cond(n['And']['left'], false_lbl)
            right = gen_cond(n['And']['right'], false_lbl)
            return left + right
        if 'Or' in n:
            mid_lbl = f"L{new_temp()}"
            left = gen_cond(n['Or']['left'], mid_lbl)
            right = gen_cond(n['Or']['right'], false_lbl)
            return left + [f"JMP {mid_lbl}", f"{mid_lbl}:"] + right
        return cond

    def walk(n):
        if 'System' in n:
            for d in n['System']['DeclList']:
                gather_vars(d)
            for s in n['System']['StmtList']:
                walk(s)
        elif 'Assignment' in n:
            gather_vars(n['Assignment'])
            code, res = gen_expr(n['Assignment']['expr'])
            asm_code.extend(code)
            emit_line(f"MOV {n['Assignment']['var']}, {res}")
        elif 'While' in n:
            start_lbl = f"L{new_temp()}"
            end_lbl = f"L{new_temp()}"
            emit_line(f"{start_lbl}:")
            asm_code.extend(gen_cond(n['While']['cond'], end_lbl))
            for s in n['While']['body']:
                walk(s)
            emit_line(f"JMP {start_lbl}")
            emit_line(f"{end_lbl}:")

    walk(node)

    data_section = [".data"] + [f"{v} DW 0" for v in sorted(used_vars)] + [".code"]
    return data_section + asm_code + ["END"]

def run_compiler(code):
    global errors, parse_steps, input_tokens, stack_sim, symbol_table, annotated_ast, abstract_ast
    errors.clear(); parse_steps.clear(); input_tokens.clear(); stack_sim.clear(); symbol_table.clear(); annotated_ast = {}; abstract_ast = {}

    lexer.lineno = 1
    lexer.input(code)
    tokens_output = []
    while True:
        tok = lexer.token()
        if not tok: break
        tokens_output.append(f"{tok.lineno:3}: {tok.type:12} {tok.value}")

    input_lines.clear()
    input_lines.extend(code.splitlines())
    lexer.input(code)
    ast = parser.parse(code, lexer=lexer)

    semantic_check()
    if ast: check_expr_types(ast)

    if errors:
        return "", "\n".join(errors), "", "", "", "", "", "", ""

    unoptimized_tac = generate_tac(ast)
    optimized_tac = fold_constants(unoptimized_tac)
    asm = generate_assembly(ast)

    trace_output = [f"{'STACK':<30} | {'INPUT':<30} | ACTION", "="*80]
    for i, (lhs, rhs) in enumerate(parse_steps):
        stack_str = stack_sim[i] if i < len(stack_sim) else ''
        input_str = input_tokens[i] if i < len(input_tokens) else ''
        trace_output.append(f"{stack_str:<30} | {input_str:<30} | {lhs} -> {rhs}")

    symbol_table_output = "\n".join(f"{k} : {v}" for k, v in symbol_table.items())
    annotated_ast_output = json.dumps(annotated_ast, indent=2)
    abstract_ast_output = json.dumps(abstract_ast, indent=2)

    return (
        "\n".join(tokens_output),
        "\n".join(errors),
        "\n".join(unoptimized_tac),
        "\n".join(optimized_tac),
        "\n".join(trace_output),
        symbol_table_output,
        annotated_ast_output,
        "\n".join(asm),
        abstract_ast_output
    )

class RoundedText(tk.Text):
    def __init__(self, master, **kwargs):
        super().__init__(master, **kwargs)
        self.config(relief='flat', bd=0, highlightthickness=0)

    def set_content(self, content: str):
        self.config(state='normal')
        self.delete('1.0', tk.END)
        self.insert(tk.END, content)
        self.config(state='disabled')

class TACApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Compiler")
        self.root.geometry("1100x750")
        self.is_dark_mode = True
        self.setup_styles()
        self.setup_editor()
        self.setup_buttons()
        self.setup_tabs()
        self.apply_theme()

    def setup_styles(self):
        self.style = ttk.Style()
        self.style.theme_use('default')

    def apply_theme(self):
        if self.is_dark_mode:
            bg_main = '#2b2b2b'
            bg_frame = '#3c3f41'
            fg_text = '#dcdcdc'
            tab_bg = '#4e5254'
            btn_bg = '#4e5254'
            btn_fg = '#ffffff'
            editor_bg = '#2b2b2b'
        else:
            bg_main = '#f5f5f5'
            bg_frame = '#ffffff'
            fg_text = '#333333'
            tab_bg = '#e0e0e0'
            btn_bg = '#e0e0e0'
            btn_fg = '#000000'
            editor_bg = '#ffffff'

        self.root.configure(bg=bg_main)
        self.editor.config(bg=editor_bg, fg=fg_text, insertbackground=fg_text)
        self.style.configure('TNotebook', background=tab_bg, borderwidth=0)
        self.style.configure('TNotebook.Tab', background=tab_bg, foreground=btn_fg, padding=(15,10), font=('Segoe UI', 11, 'bold'))
        self.style.map('TNotebook.Tab', background=[('selected', bg_main)], foreground=[('selected', fg_text)])

    def setup_editor(self):
        self.editor_frame = tk.Frame(self.root)
        self.editor_frame.pack(fill='both', padx=15, pady=10, expand=True)
        self.editor_label = tk.Label(self.editor_frame, text="Input Code", font=('Segoe UI', 14, 'bold'))
        self.editor_label.pack(anchor='w', padx=10, pady=5)
        self.editor = RoundedText(self.editor_frame, wrap='word', height=15, font=('Fira Code', 12))
        self.editor.pack(fill='both', expand=True, padx=10, pady=(0,10))

    def setup_buttons(self):
        btn_frame = tk.Frame(self.root)
        btn_frame.pack(pady=8)
        button_cfg = {'font': ('Segoe UI', 11), 'padx': 15, 'pady': 5, 'bd': 0, 'relief': 'flat'}
        tk.Button(btn_frame, text="Load File", command=self.load_file, **button_cfg).pack(side='left', padx=8)
        tk.Button(btn_frame, text="Run Compiler", command=self.run, **button_cfg).pack(side='left', padx=8)
        tk.Button(btn_frame, text="Save Outputs", command=self.save_outputs, **button_cfg).pack(side='left', padx=8)
        tk.Button(btn_frame, text="Clear All", command=self.clear_all, **button_cfg).pack(side='left', padx=8)
        tk.Button(btn_frame, text="Change Theme", command=self.toggle_theme, **button_cfg).pack(side='left', padx=8)

    def setup_tabs(self):
        self.tabs = ttk.Notebook(self.root)
        self.tabs.pack(fill='both', expand=True, padx=15, pady=10)

        # Token table setup
        self.token_frame = ttk.Frame(self.tabs)
        self.token_table = ttk.Treeview(self.token_frame, columns=("Line", "Token", "Value"), show='headings')
        self.token_table.heading("Line", text="Line")
        self.token_table.heading("Token", text="Token")
        self.token_table.heading("Value", text="Value")
        self.token_table.column("Line", width=60, anchor='center')
        self.token_table.column("Token", width=120, anchor='center')
        self.token_table.column("Value", width=400, anchor='w')
        self.token_table.pack(fill='both', expand=True, padx=10, pady=10)
        self.tabs.add(self.token_frame, text="Tokens")

        # Text-based tabs
        self.error_text = self.create_tab("Errors")
        self.tac_text = self.create_tab("Unoptimized TAC")
        self.optimized_tac_text = self.create_tab("Optimized TAC")
        self.symbol_text = self.create_tab("Symbol Table")
        self.ast_text = self.create_tab("Annotated AST")
        self.abstract_ast_text = self.create_tab("AST")
        self.assembly_text = self.create_tab("Assembly")

    def create_tab(self, title):
        frame = ttk.Frame(self.tabs)
        text = RoundedText(frame, wrap='word', font=('Fira Code', 11))
        text.pack(fill='both', expand=True, padx=10, pady=10)
        self.tabs.add(frame, text=title)
        return text

    def toggle_theme(self):
        self.is_dark_mode = not self.is_dark_mode
        self.apply_theme()

    def load_file(self):
        file_path = filedialog.askopenfilename(filetypes=[("Text Files", "*.txt")])
        if file_path:
            with open(file_path, 'r') as f:
                self.editor.delete('1.0', tk.END)
                self.editor.insert(tk.END, f.read())

    def run(self):
        code = self.editor.get("1.0", tk.END).strip()
        tokens, errs, unoptimized_tac, optimized_tac, trace, symtab, astout, asmout, abstractout = run_compiler(code)
        self.populate_token_table(tokens)
        self.update_tab(self.error_text, errs or "No errors.")
        self.update_tab(self.tac_text, unoptimized_tac)
        self.update_tab(self.optimized_tac_text, optimized_tac)
        self.update_tab(self.symbol_text, symtab)
        self.update_tab(self.ast_text, astout)
        self.update_tab(self.assembly_text, asmout)
        self.update_tab(self.abstract_ast_text, abstractout)

    def populate_token_table(self, token_str):
        self.token_table.delete(*self.token_table.get_children())
        for line in token_str.strip().split('\n'):
            if line.strip():
                parts = line.split(None, 2)
                if len(parts) == 3:
                    lineno, token, value = parts
                    self.token_table.insert('', 'end', values=(lineno.strip(':'), token, value))

    def save_outputs(self):
        save_dir = filedialog.askdirectory()
        if save_dir:
            with open(os.path.join(save_dir, "unoptimized_tac_output.txt"), "w") as f:
                f.write(self.tac_text.get("1.0", tk.END))
            with open(os.path.join(save_dir, "optimized_tac_output.txt"), "w") as f:
                f.write(self.optimized_tac_text.get("1.0", tk.END))
            with open(os.path.join(save_dir, "symbol_table.txt"), "w") as f:
                f.write(self.symbol_text.get("1.0", tk.END))
            try:
                ast_data = json.loads(self.ast_text.get("1.0", tk.END))
                with open(os.path.join(save_dir, "annotated_ast.json"), "w") as fjson:
                    json.dump(ast_data, fjson, indent=2)
                abstract_data = json.loads(self.abstract_ast_text.get("1.0", tk.END))
                with open(os.path.join(save_dir, "ast.json"), "w") as fjson:
                    json.dump(abstract_data, fjson, indent=2)
            except json.JSONDecodeError:
                messagebox.showerror("Save Error", "AST output is not valid JSON.")
            messagebox.showinfo("Saved", "Outputs saved to selected directory.")

    def clear_all(self):
        self.editor.delete('1.0', tk.END)
        for widget in [self.error_text, self.tac_text, self.optimized_tac_text, self.symbol_text, self.ast_text, self.assembly_text, self.abstract_ast_text]:
            self.update_tab(widget, '')
        self.token_table.delete(*self.token_table.get_children())

    def update_tab(self, tab_widget, content):
        tab_widget.config(state='normal')
        tab_widget.delete('1.0', tk.END)
        tab_widget.insert(tk.END, content)
        tab_widget.config(state='disabled')

if __name__ == '__main__':
    root = tk.Tk()
    app = TACApp(root)
    root.mainloop()