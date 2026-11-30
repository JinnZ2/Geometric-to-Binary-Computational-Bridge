import hashlib
import json

class NCMMathCache:
    def __init__(self):
        # This represents the NCM Codebook Levels
        # Level 1: Operator (Coarse)
        # Level 2: Operand Types (Medium)
        # Level 3: Specific Variable Signature (Fine)
        self.codebook = {
            "L1": {"ADD": 0, "MUL": 1, "SUB": 2},
            "L2": {"VAR_CONST": 0, "VAR_VAR": 1, "CONST_CONST": 2},
            "L3": {} # Dynamically populated as we see specific variable patterns
        }
        
        # The COBOL Ledger (Simulating an indexed flat file)
        # Key: The NCM composite code. Value: Fixed-point exact result.
        self.cobol_ledger = {}
        
        self.void_count = 0

    def _quantize_ast(self, ast_string):
        """
        Simulates NCM vector quantization on a mathematical expression.
        In reality, this would use a Tree-Transformer to embed the AST.
        """
        # Simplified parsing for demonstration
        if "+" in ast_string:
            op_code = self.codebook["L1"]["ADD"]
            operands = ast_string.split("+")
        elif "*" in ast_string:
            op_code = self.codebook["L1"]["MUL"]
            operands = ast_string.split("*")
        else:
            return "VOID"

        # Analyze operands (Variable vs Constant)
        has_var = any(c.isalpha() for c in operands[0] + operands[-1])
        has_const = any(c.isdigit() for c in operands[0] + operands[-1])
        
        if has_var and has_const:
            type_code = self.codebook["L2"]["VAR_CONST"]
        elif has_var and has_var:
            type_code = self.codebook["L2"]["VAR_VAR"]
        else:
            type_code = self.codebook["L2"]["CONST_CONST"]

        # Level 3: The exact variable signature (This is the "fine" picture)
        signature = "".join(sorted([c for c in ast_string if c.isalpha()]))
        if signature not in self.codebook["L3"]:
            self.codebook["L3"][signature] = len(self.codebook["L3"]) + 10

        sig_code = self.codebook["L3"][signature]
        
        # Return the composite NCM key
        return f"{op_code}-{type_code}-{sig_code}"

    def evaluate(self, ast_string, variables):
        """
        The main math bridging protocol.
        """
        # 1. Get the NCM Picture (Quantized Code)
        ncm_key = self._quantize_ast(ast_string)
        
        if ncm_key == "VOID":
            print(f"[VOID] Cannot quantize: {ast_string}. Falling back to raw parser.")
            return "CALCULATE_RAW"
            
        print(f"-> NCM Picture generated: {ncm_key} for '{ast_string}'")

        # 2. Check the COBOL Ledger
        if ncm_key in self.cobol_ledger:
            print(f"   [CACHE HIT] Found exact prior computation in COBOL ledger.")
            
            # Pull the mathematical transformation (Effort)
            cached_data = self.cobol_ledger[ncm_key]
            operator = cached_data["operator"]
            
            # Apply the Flow (Current variables) to the Effort (Cached Structure)
            # Note: We use exact decimal math (simulating COBOL PIC clauses)
            val1 = variables[cached_data["vars"][0]]
            val2 = variables[cached_data["vars"][1]]
            
            if operator == "+":
                result = val1 + val2
            elif operator == "*":
                result = val1 * val2
                
            print(f"   [EXECUTION] Applied cached formula structure to new values: {result}")
            return result
            
        else:
            # 3. Cache Miss (Calculate and Commit)
            print(f"   [CACHE MISS] Snippet not in NCM. Computing and committing to COBOL ledger.")
            
            # Parse and calculate (simulating the raw math engine)
            if "+" in ast_string:
                vars_involved = [v for v in variables.keys() if v in ast_string]
                result = sum(variables[v] for v in vars_involved)
                operator = "+"
            elif "*" in ast_string:
                vars_involved = [v for v in variables.keys() if v in ast_string]
                result = 1
                for v in vars_involved: result *= variables[v]
                operator = "*"
                
            # Commit the structure (Effort) to the COBOL Ledger
            self.cobol_ledger[ncm_key] = {
                "ast": ast_string,
                "operator": operator,
                "vars": vars_involved,
                "cached_result": f"{result:.4f}" # Fixed point precision
            }
            
            print(f"   [EXECUTION] Raw calculation complete: {result}")
            return result

# ==========================================
# SIMULATING THE MATH PROTOCOL
# ==========================================
if __name__ == "__main__":
    engine = NCMMathCache()
    
    # --- First Run (Cold Cache) ---
    print("--- RUN 1: Calculating f(x, y) = x + y ---")
    vars_1 = {"x": 5.0, "y": 10.0}
    res_1 = engine.evaluate("x + y", vars_1)
    print(f"Result: {res_1}\n")

    # --- Second Run (Same Structure, Different Variables) ---
    print("--- RUN 2: Calculating f(a, b) = a + b (Using Cache) ---")
    # Because the NCM quantizes based on the *picture* (Operation: ADD, Type: VAR_VAR, Sig: ab)
    # It won't hit the exact same key because the variable signature is different.
    vars_2 = {"a": 20.0, "b": 30.0}
    res_2 = engine.evaluate("a + b", vars_2)
    print(f"Result: {res_2}\n")

    # --- Third Run (Exact Match Structure, New Values) ---
    print("--- RUN 3: Calculating x + y again, new values ---")
    vars_3 = {"x": 100.0, "y": 250.0}
    res_3 = engine.evaluate("x + y", vars_3)
    print(f"Result: {res_3}\n")
