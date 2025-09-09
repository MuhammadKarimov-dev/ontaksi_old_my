import sqlite3
import json

# 1. Bazaga ulan
conn = sqlite3.connect('db.sqlite3')
cursor = conn.cursor()

# 2. To‘g‘ri jadval nomi bilan ma'lumotlarni o‘qish
cursor.execute("SELECT * FROM announcement_telegramchannel")
columns = [desc[0] for desc in cursor.description]
rows = cursor.fetchall()

# 3. JSON ko‘rinishga o‘tkazish
json_data = [dict(zip(columns, row)) for row in rows]

# 4. Faylga yozish
with open("kanallar.json", "w", encoding='utf-8') as f:
    json.dump(json_data, f, indent=4, ensure_ascii=False)

print("✅ Kanallar JSON faylga saqlandi!")
conn.close()
