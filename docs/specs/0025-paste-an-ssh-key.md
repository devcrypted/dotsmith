# 0025: Paste an SSH key

Status: done

## Why

`dotsmith ssh` takes a key from a file, a pipe or Bitwarden. The simplest way on a new machine, pasting it,
is missing.

## Decisions

- The private key can be pasted; the public key is made from it, never asked for. (owner)
- What is pasted is not shown. (plan)

## Behaviour

- `dotsmith ssh --paste`, and `[p]aste` in the question where the key is. It reads until the key's
  `-----END … PRIVATE KEY-----` line, without echo; Ctrl-C stops and changes nothing.
- A key whose line breaks became spaces on the way (some password managers do that) is put right again.
- Text that is not a private key is refused with exit 4. A pasted public key gets its own message.
- Everything after that is as for the other sources (spec 0017). An encrypted key asks for its passphrase to
  make the public key.

## Acceptance

- [x] A pasted key gives both files with modes 600 and 644, and the public key belongs to it.
- [x] Nothing pasted is visible on the terminal or in the output.
- [x] A key on one line works; a public key and other text are refused.
- [x] Without a terminal, `--paste` exits 2.

## Docs to update

- `docs/usage.md`
