import sqlite3
import json

conn = sqlite3.connect('../training.db')
c = conn.cursor()
users = c.execute("SELECT id, email FROM users WHERE email LIKE '%a@gmail.com%'").fetchall()
print("Users:", users)
if users:
    uid = users[0][0]
    policies = c.execute("SELECT id, title FROM policies WHERE title LIKE '%IncomeNow%'").fetchall()
    print("Policies:", policies)
    if policies:
        pid = policies[0][0]
        c.execute("UPDATE policies SET assigned_to_users=? WHERE id=?", (json.dumps([uid]), pid))
        conn.commit()
        print("Updated policy", pid, "for user", uid)
conn.close()
