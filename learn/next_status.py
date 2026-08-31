def next_status(current,event):
    if current == "EMPTY" and event == "bind":
        return "WAITING"
    if current == "WAITING" and event == "OCCUPIED_STABLE":
        return "READY"
    if current == "READY" and event == "EMPTY_STABLE":
        return "EMPTY"
    if current == "EMPTY" and event == "OCCUPIED_STABLE":
        return "EMPTY"
    return current

def stable_report(frames,n):
    if len(frames) >= n and frames[-n:] == ["occupied"]*n:
        return "occupied"
    if len(frames) >= n and frames[-n:] == ["empty"]*n:
        return "empty"
    return None


print(stable_report(["occupied", "occupied"], 3)) #None
print(stable_report(["occupied", "occupied", "occupied"], 3)) #occupied
print(stable_report(["empty", "occupied", "occupied", "occupied"], 3)) #occupied
print(stable_report(["empty", "occupied", "empty", "occupied"], 3)) #None
print(stable_report(["empty", "empty", "empty"], 3)) #empty

