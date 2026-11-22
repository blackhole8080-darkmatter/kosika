points = []
for i in range(5000):
    points.append((i, i + 1))
print(sum(x + y for x, y in points))
