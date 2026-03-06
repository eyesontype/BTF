# InterleaveSplit Version Control

## Sync commands

- Push repo version to Glyphs Scripts:

```bash
./scripts/sync_to_glyphs.sh
```

- Pull current Glyphs Scripts version back to repo:

```bash
./scripts/sync_from_glyphs.sh
```

## Typical workflow

```bash
./scripts/sync_from_glyphs.sh
git add .
git commit -m "feat: update split logic"
./scripts/sync_to_glyphs.sh
```
