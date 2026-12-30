import math
from collections import defaultdict
from flask import Flask, jsonify, render_template
from fivedollarfootball import Client

app = Flask(__name__)
client = Client("fb_live_6jSYqpL8XlxV8YA0SrSdLoxyDfs0vWLD")

def poisson_over(lam, line):
    k = int(math.floor(line))
    p_under = sum(math.exp(-lam) * lam**i / math.factorial(i) for i in range(k + 1))
    return 1 - p_under

def avg(d, team, default=1.5):
    v = d.get(team, [])
    return sum(v) / len(v) if v else default

def get_picks():
    goals_for, goals_against = defaultdict(list), defaultdict(list)
    corners_for, corners_against = defaultdict(list), defaultdict(list)
    cards_for, cards_against = defaultdict(list), defaultdict(list)

    try:
        leagues = client.leagues()
    except Exception as e:
        print("leagues error:", e)
        return []

    for lg in leagues[:5]:
        try:
            finished = client.league_fixtures(lg["id"], status="finished")
        except Exception as e:
            print("league_fixtures error:", e)
            continue
        for m in finished:
            try:
                h = m["teams"]["home"]["name"]
                a = m["teams"]["away"]["name"]
                hg = m.get("goals", {}).get("home", 0) or 0
                ag = m.get("goals", {}).get("away", 0) or 0
                hc = m.get("corners", {}).get("home", 0) or 0
                ac = m.get("corners", {}).get("away", 0) or 0
                hy = (m.get("cards", {}).get("home", {}).get("yellow", 0) or 0) + \
                     (m.get("cards", {}).get("home", {}).get("red", 0) or 0)
                ay = (m.get("cards", {}).get("away", {}).get("yellow", 0) or 0) + \
                     (m.get("cards", {}).get("away", {}).get("red", 0) or 0)
                goals_for[h].append(hg); goals_against[h].append(ag)
                goals_for[a].append(ag); goals_against[a].append(hg)
                corners_for[h].append(hc); corners_against[h].append(ac)
                corners_for[a].append(ac); corners_against[a].append(hc)
                cards_for[h].append(hy); cards_against[h].append(ay)
                cards_for[a].append(ay); cards_against[a].append(hy)
            except Exception:
                continue

    picks = []
    try:
        fixtures = client.fixtures()
    except Exception as e:
        print("fixtures error:", e)
        return []

    for m in fixtures:
        try:
            home = m["teams"]["home"]["name"]
            away = m["teams"]["away"]["name"]
            markets = client.fixture_odds(m["id"])["bookmakers"][0]["odds"]
        except Exception:
            continue

        # BTTS
        btts = markets.get("btts", {}).get("closing", {})
        if btts and "yes" in btts:
            lam_h = (avg(goals_for, home) + avg(goals_against, away)) / 2
            lam_a = (avg(goals_for, away) + avg(goals_against, home)) / 2
            p = (1 - math.exp(-lam_h)) * (1 - math.exp(-lam_a))
            ev = p * btts["yes"] - 1
            if ev > 0.02:
                picks.append((ev, f"{home} vs {away}", "BTTS Yes", btts["yes"], p))

        # Goals Over
        gl = markets.get("goal_line", {}).get("closing", {})
        if gl and "line" in gl and "over" in gl:
            lam = (avg(goals_for, home) + avg(goals_against, away)
                   + avg(goals_for, away) + avg(goals_against, home)) / 2
            p = poisson_over(lam, gl["line"])
            ev = p * gl["over"] - 1
            if ev > 0.02:
                picks.append((ev, f"{home} vs {away}", f"Goals Over {gl['line']}", gl["over"], p))

        # Corners Over
        cl = markets.get("corner_line", {}).get("closing", {})
        if cl and "line" in cl and "over" in cl:
            lam = (avg(corners_for, home, 5) + avg(corners_against, away, 5)
                   + avg(corners_for, away, 5) + avg(corners_against, home, 5)) / 2
            p = poisson_over(lam, cl["line"])
            ev = p * cl["over"] - 1
            if ev > 0.02:
                picks.append((ev, f"{home} vs {away}", f"Corners Over {cl['line']}", cl["over"], p))

        # Cards Over
        cardl = markets.get("card_line", {}).get("closing", {})
        if cardl and "line" in cardl and "over" in cardl:
            lam = (avg(cards_for, home, 2) + avg(cards_against, away, 2)
                   + avg(cards_for, away, 2) + avg(cards_against, home, 2)) / 2
            p = poisson_over(lam, cardl["line"])
            ev = p * cardl["over"] - 1
            if ev > 0.02:
                picks.append((ev, f"{home} vs {away}", f"Cards Over {cardl['line']}", cardl["over"], p))

    picks.sort(reverse=True)
    return picks

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/picks")
def api_picks():
    picks = get_picks()
    return jsonify({
        "picks": [
            {"match": m, "market": mk, "odds": o, "prob": p, "ev": ev}
            for ev, m, mk, o, p in picks
        ]
    })

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
