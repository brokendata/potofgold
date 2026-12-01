# 🧪 Synthetic cleanup sample

Reused from perp's [synthetic account demonstration](https://github.com/brokendata/perp/tree/main/sample/account-risk)
and its [fixture builder](https://github.com/brokendata/perp/blob/main/scripts/build_account_sample.py).
Every credential is invented. No assessment inputs or personal account data are used.

| File | Purpose |
| --- | --- |
| `recovery.potfile` | The original five demo recoveries: four NTLM records and one synthetic LM-half record. |
| `duplicates.potfile.old` | The first two records repeated, with a UTF-8 BOM and CRLF endings. |
| `demo-passwords.txt` | The same five literal passwords for the optional wordlist workflow. |

```bash
python3 ./potofgold.py ./sample --format hashcat --output-root ./cleaned
python3 ../perp/perp.py --potofgold-run ./cleaned/results-TIMESTAMP

# Password-only workflow
python3 ./potofgold.py --wordlist ./sample/demo-passwords.txt --output-root ./cleaned
python3 ../perp/perp.py --potofgold-run ./cleaned/results-TIMESTAMP --potofgold-view passwords
```

The potfile run reads **7 valid records**, removes **2 duplicate entries**, and
exports **5 distinct entries / 5 distinct passwords**, with **0 rejects and 0
conflicting hashes**. The wordlist-only run has 0 potfile entries and 5 passwords.
No inventory is included, so this example does not establish account exposure
or distinguish ambiguous bare digest types in perp without inventory context.

The LM-half key is deliberately synthetic and is not proof of a valid LM password
calculation. It demonstrates transport and parsing, as in the source fixture.
