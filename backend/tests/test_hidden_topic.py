"""A hidden category (Književnost): not choosable, its bound words fill only the topics it lists."""
from api.bank import all_options
from skandi.cells import TOKEN_ID
from skandi.pack import Pack, Topic, Word, usable, word_weights


def _word(i, answer, topics, clue_topics):
    cells = tuple(answer)
    return Word(id=i, answer=answer, cells=cells, tokens=tuple(TOKEN_ID[c] for c in cells),
                topics=frozenset(topics), band=1, clues=tuple(f"trag {k}" for k in range(len(clue_topics))),
                filler=False, clue_topics=tuple(clue_topics))


def _pack():
    topics = [Topic("bih", "BiH", ""), Topic("sport", "Sport", ""),
              Topic("knjizevnost", "Književnost", "", hidden=True, fills_in=("bih",))]
    words = [_word(0, "LT", ["knjizevnost"], ["knjizevnost"]),     # a writer's initials
             _word(1, "SONET", ["knjizevnost"], [None])]           # a literary term
    return Pack("bs-t", "bs", topics, words)


def test_hidden_topic_is_not_choosable():
    p = _pack()
    assert [t.slug for t in p.choosable] == ["bih", "sport"]
    assert {o.topic for o in all_options(p)} == {None, "bih", "sport"}


def test_hidden_words_fill_only_listed_topics():
    p = _pack()
    lt = p.words[0]
    assert usable(lt, "bih", p.fills) and usable(lt, None, p.fills)
    assert not usable(lt, "sport", p.fills)
    assert word_weights(p, "bih", "medium")[0] > 0
    assert word_weights(p, "sport", "medium")[0] == 0.0


def test_unbound_hidden_words_fill_everywhere():
    p = _pack()
    assert all(word_weights(p, t, "medium")[1] > 0 for t in (None, "bih", "sport"))
