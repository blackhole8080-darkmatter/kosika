text = ""
for i in range(1000):
    text = text + "w" + str(i) + " "
found = 0
j = 0
while j < 1000:
    if ("w" + str(j) + " ") in text:
        found += 1
    j += 1
print(found)
