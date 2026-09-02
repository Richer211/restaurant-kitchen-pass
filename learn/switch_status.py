def item_next(current,event):
    if current == "queued" and event == "serve":
        return "on_slot"
    elif current == "on_slot" and event == "pickup":
        return  "done"
    elif current == "on_slot" and event == "unbind":
        return "queued"
    elif current == "done" and event == "serve": # The dish is done and if it is served again, next status stays done.
        return "done"
    else:
        return current

print(item_next("queued","serve"))
print(item_next("on_slot","pickup"))
print(item_next("on_slot","unbind"))
print(item_next("done","serve"))
print(item_next("queued","pickup")) # The dish is queued and if it is picked up again, next status is queued.
print(item_next("queued","serve")) # The dish is queued and if it is served again, next status is on_slot.