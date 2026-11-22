text = ""
for i in range(3000):
    text = text + "w" + str(i) + " "
words = text.split(" ")
print(sum(len(word) for word in words))
