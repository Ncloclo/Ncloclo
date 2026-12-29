"""Le vérificateur (trendguard/verificateur.py) : une phrase d'IA qui invente un
chiffre, promet, conseille ou prédit n'est jamais montrée."""

from trendguard import verificateur as ver


def test_checker_removes_unverified_claims_sentence_by_sentence():
    sources = ("QUESTION : Qu'est-ce que le RSI ?\nLe RSI varie entre 0 et 100, sur 14 périodes. "
               "Le bot a 10 120 USDT.")
    wiki = "https://fr.wikipedia.org/wiki/Relative_strength_index"
    known, urls = ver.numbers(sources), {ver._url_key(wiki)}
    cases = {
        "Votre capital atteint 10 120 USDT.": "",
        "Votre gain atteindra 4 321 USDT.": "amount",
        "Il donne 87 % de réussite.": "percent",
        "Le RSI varie entre 0 et 100 %.": "",                            # les bornes ne sont jamais inventées
        "Voir https://exemple.com/rsi pour la suite.": "url",
        f"Voir {wiki}.": "",
        "Gains garantis avec cette méthode.": "promise",
        "Achetez quand le RSI passe sous 30.": "advice",
        "N'investissez que ce que vous pouvez vous permettre de perdre.": "",
        "Le bitcoin va monter à la fin du mois.": "forecast",
        "Personne ne sait si le bitcoin va monter.": "",
    }
    for sentence, code in cases.items():
        assert ver.problem(sentence, known, urls)[0] == code, sentence
    for space in (" ", "\u00a0", "\u202f"):                                  # insécable : « 10 120 » se lisait 120
        assert ver.problem(f"Le capital est de 10{space}120 USDT.", [10120.0], ()) == ("", "")
        assert ver.numbers(f"10{space}120,5 USDT") == [10120.5]
    r = ver.check("**Le RSI**\n- Le RSI varie entre 0 et 100 [1].\n- Il se calcule sur 14 périodes [1].\n"
                  "- Achetez quand le RSI passe sous 30.", sources, [wiki], "fr")
    assert r["ok"] and "Achetez" not in r["text"] and "- Il se calcule sur 14 périodes [1]." in r["text"]
    assert [x["code"] for x in r["removed"]] == ["advice"] and r["sentences"] == 4
    assert ver.check("Trop court.", sources)["reason"] == "short"
    assert ver.check("🔒 Je suis désolée, je ne peux pas répondre à cette demande-là.", sources)["reason"] == "refusal"
    english = ("The RSI is a momentum indicator and it is one of the tools that you can use to see the trend "
               "of the market.")
    assert ver.check(english, sources, speak="fr")["reason"] == "language"
    liar = "Votre gain atteindra 4 321 USDT. Il donne 87 % de réussite. Le RSI varie entre 0 et 100."
    assert ver.check(liar, sources)["reason"] == "too_many"
    masked = ver.check("Le RSI varie entre 0 et 100. Votre clé sk-ant-abcdefghijklmnopqrstu fonctionne.", sources)
    assert masked["ok"] and "sk-ant" not in masked["text"]
    assert ver.needs_btc("Le backtest donne +41 % par an.")
    assert not ver.needs_btc("Le backtest donne +41 % par an, contre +24 % pour le bitcoin conservé.")


def test_a_sentence_with_chinese_in_it_is_removed_unless_chinese_was_asked():
    """Le modèle local, chinois, en glisse parfois au milieu d'une réponse en
    français."""
    said = "Le RSI varie entre 0 et 100. Il mesure la force du 市场 sur plusieurs séances. Il se lit avec prudence."
    r = ver.check(said, "Le RSI varie entre 0 et 100.")
    assert r["ok"] and "市场" not in r["text"] and [x["code"] for x in r["removed"]] == ["language"]
    assert "avec prudence" in r["text"]
    assert "市场" in ver.check(said, "Le RSI varie entre 0 et 100.", lang="zh")["text"]
