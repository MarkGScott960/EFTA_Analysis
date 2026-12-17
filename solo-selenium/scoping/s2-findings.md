# S-2 findings: name-string profile

Run 2026-12-16 by Mark with `run-names.bat`. 39,963 sender and recipient strings from the S-1 sample, 0 file errors, 0.5 minutes. Full tables: `../data/scoping/names-summary.md` (git-ignored). This file holds aggregate results only.

Limits: the header reader is throwaway code with no measured accuracy, so some patterns below are its mistakes, not the corpus's; where that is likely it is said. No strings were seen by anyone; conclusions about what a shape "is" are inferences from the shape code.

## Findings, most consequential first

1. **Quoted headers carry most of the party data in some sets.** Share of sender strings that come from quoted or forwarded headers: set 08 64%, set 12 79%, set 09 42%, set 10 40%, set 11 27%; set 04 100%. Dropping quoted messages would discard most of sets 08 and 12.

2. **Blank party fields are common and uneven.** Blank senders: set 12 79%, set 08 45%, sets 10 and 11 25%, set 09 15%. A further 6% to 9% of non-blank strings are punctuation only (a lone quote mark or apostrophe), which reads as the residue of a redacted or unreadable name. "Blank" must be defined on usable content, not on string length.

3. **Partial redaction is a real category, in at least two forms.** (a) A name followed by an opening bracket and nothing else (3.7% of senders): name visible, address gone. (b) An all-caps tag in parentheses standing alone (1.7% of senders, 2.8% of recipients), the same tag that elsewhere follows a "Last, First" name: name gone, organization tag visible. Form (b) means a redacted person can still be attributed to an organization from the string itself.

4. **Names are concentrated in a head and scattered in a tail.** 5,475 distinct name keys in 25,005 usable strings. The top 10 keys carry 30.5% of strings, the top 100 carry 53.2%, the top 1,000 carry 79.3%. Keys seen once are 69% of keys but 15% of strings. One key alone carries 7.9%.

5. **The same name is written many ways.** Among the 1,000 most frequent keys the median is 2 written forms, 120 keys have 5 or more, and one has 128. 78% of the 300 most frequent keys have another key within two letter edits. (The script's "share of volume" figure for near-duplicates, 126.8%, double-counts and should be ignored; the method was mine and it was wrong.)

6. **Addresses are scarce, concentrated, and themselves damaged.** A valid address appears on 4% to 34% of non-blank strings depending on set and role (consistent with H-05). Only 429 distinct addresses occur in the sample, and 72% are at one webmail domain. OCR corrupts addresses: a misread spelling of that domain accounts for about 6% of its occurrences, and about 1% of senders show a registered-trademark sign where the at sign should be. 15.6% of addresses appear with more than one name key, and 12.6% of name keys with more than one address. An address is the best key available but not a clean one.

7. **Many strings are a single word.** Among non-blank strings: set 08 23% to 34%, set 12 12% to 27%, sets 09 to 11 6% to 13%. A single word cannot be tied to a person on its own.

8. **Case and format vary by set.** All-caps names: set 08 22% to 25%, others 1% to 10%. "Last, First" comma order: up to 23.5% (set 09 cc). Titles (Mr., Dr.) and "on behalf of" are rare (under 1%).

9. **Some fields hold more than one thing.** 5.8% of distinct keys are 40 letters or longer, and one common recipient shape is a name followed by a date and time. Either several names ran together or a neighboring field bled in. At least part of this is the throwaway reader; it is also exactly the error the production parser must be tested against.

10. **Non-ASCII characters appear in 1% to 8% of strings**, mostly OCR symbols by the look of the shapes. Cleaning must be explicit about each one it rewrites.
