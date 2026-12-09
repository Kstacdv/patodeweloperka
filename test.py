import json, glob, collections
s = json.load(open(sorted(glob.glob("bronze/gios/stations_all_*.json"))[-1], encoding="utf-8"))
print(collections.Counter(x["Nazwa miasta"] for x in s if x["Nazwa miasta"] in
      {"Warszawa","Kraków","Wrocław","Łódź","Poznań","Gdańsk","Gdynia","Szczecin","Bydgoszcz",
       "Lublin","Katowice","Białystok","Częstochowa","Radom","Rzeszów"}))