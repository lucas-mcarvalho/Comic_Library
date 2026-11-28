"""Ordem das páginas no leitor: páginas duplas e leitura da direita para a esquerda (mangá).

Sem Qt, para poder ser testado. Um "spread" é o que aparece na tela de uma vez:
uma página, ou duas lado a lado. Os índices são sempre na ordem do arquivo;
só a posição na tela muda quando a leitura é da direita para a esquerda.
"""

Spread = tuple[int, ...]


def build_spreads(page_count: int, double_page: bool, wide_pages: frozenset[int] = frozenset()) -> list[Spread]:
    """Agrupa as páginas do jeito que aparecem na tela.

    Nas páginas duplas, a capa fica sozinha (como num livro aberto) e as páginas largas,
    que já são duas páginas escaneadas juntas, também.
    """
    if not double_page:
        return [(index,) for index in range(page_count)]

    spreads: list[Spread] = []
    index = 0
    if page_count:
        spreads.append((0,))
        index = 1
    while index < page_count:
        if index in wide_pages or index + 1 >= page_count or index + 1 in wide_pages:
            spreads.append((index,))
            index += 1
        else:
            spreads.append((index, index + 1))
            index += 2
    return spreads


def spread_index(spreads: list[Spread], page: int) -> int:
    """Posição do spread que contém `page` (páginas fora do intervalo vão para a ponta mais próxima)."""
    if not spreads:
        return 0
    if page <= spreads[0][0]:
        return 0
    for position, spread in enumerate(spreads):
        if page <= spread[-1]:
            return position
    return len(spreads) - 1


def screen_order(spread: Spread, right_to_left: bool) -> Spread:
    """Páginas da esquerda para a direita na tela: no mangá, a primeira fica à direita."""
    return tuple(reversed(spread)) if right_to_left else spread


def click_goes_back(x: float, width: float, right_to_left: bool) -> bool:
    """Um clique no terço do lado de onde se veio volta a página; no resto da tela, avança."""
    if right_to_left:
        return x > width * 2 / 3
    return x < width / 3


def arrow_goes_back(key_is_left: bool, right_to_left: bool) -> bool:
    """← volta na leitura ocidental; no mangá, ← avança (a página seguinte está à esquerda)."""
    return key_is_left != right_to_left
