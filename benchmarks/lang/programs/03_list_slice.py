items = list(range(3000))
total = 0
for _ in range(50):
    kept = items[1:]
    total += len(kept)
    items = kept
print(total)
