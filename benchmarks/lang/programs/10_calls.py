def double(n):
    return n * 2

total = 0
for i in range(20000):
    total += double(i)
print(total)
