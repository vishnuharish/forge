"""Sample files and build errors for the import tests.

The MYBANK_* snippets are taken from a real run (the MyBank app) where the Coder's files
disagreed about what they import from each other. The error builders make errors in the
shape tsc reports them.
"""

MYBANK_TYPES = """// src/types.ts

export type Account = {
  id: string;
  balance: number;
};

export type Transaction = {
  id: string;
  amount: number;
};

export interface Loan {
  id: string;
}
"""


MYBANK_HOOK = """import { useState, useEffect } from 'react';

type UseLocalStorageOptions<T> = {
  key: string;
  initialValue: T;
};

const useLocalStorage = <T>(options: UseLocalStorageOptions<T>): [T, (value: T) => void] => {
  const [storedValue, setStoredValue] = useState<T>(options.initialValue);
  return [storedValue, setStoredValue];
};

export default useLocalStorage;
"""


MYBANK_UTILS = """import type { Account, Transaction, Loan } from './types';

export function formatCurrency(amount: number): string {
  return `₹${amount.toFixed(2)}`;
}

export const formatDate = (date: string): string => date;
"""


def ts1361(path: str, name: str, line: int = 5) -> dict:
    return {
        "file": path,
        "line": line,
        "column": 1,
        "message": f"TS1361: '{name}' cannot be used as a value because it was imported "
        f"using 'import type'.\n{path}(1,15): '{name}' was imported here.",
    }


HOOK = "src/hooks/useLocalStorage.ts"


def missing(path: str, name: str, code: str = "TS2304") -> dict:
    hint = f" Did you mean 'IDB{name}'?" if code == "TS2552" else ""
    return {
        "file": path,
        "line": 7,
        "column": 12,
        "message": f"{code}: Cannot find name '{name}'.{hint}",
    }


FORM = "src/components/DepositWithdrawForm.tsx"


# The Coder's first version in the MyBank run: uses Account and Transaction, never imports them.
MYBANK_FORM = """// src/components/DepositWithdrawForm.tsx

import type { Dispatch, SetStateAction } from 'react';
import { useState } from 'react';

type DepositWithdrawFormProps = {
  account: Account;
  transactions: Transaction[];
  setTransactions: Dispatch<SetStateAction<Transaction[]>>;
};
"""


def ts2614(path: str, spec: str, name: str, line: int = 1) -> dict:
    return {
        "file": path,
        "line": line,
        "column": 10,
        "message": f"TS2614: Module '\"{spec}\"' has no exported member '{name}'. "
        f"Did you mean to use 'import {name} from \"{spec}\"' instead?",
    }


def ts2613(path: str, module: str, name: str, line: int = 1) -> dict:
    return {
        "file": path,
        "line": line,
        "column": 8,
        "message": f"TS2613: Module '\"/abs/p/{module}\"' has no default export. "
        f"Did you mean to use 'import {{ {name} }} from \"/abs/p/{module}\"' instead?",
    }


PAGE = "src/pages/DashboardPage.tsx"


def ts2307(path: str, spec: str, line: int = 2) -> dict:
    return {
        "file": path,
        "line": line,
        "column": 40,
        "message": f"TS2307: Cannot find module '{spec}' or its corresponding type declarations.",
    }


CARD = "src/components/AccountCard.tsx"


MYBANK_CARD = "import type { Account } from '@/types';\nimport { formatCurrency, formatDate } from '@/utils';\n"
