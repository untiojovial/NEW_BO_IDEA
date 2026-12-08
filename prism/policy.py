"""Sequential audit: reveal vertices until the panel certifies or cannot."""

from math import inf

from .certificate import certificate, cheapest_witness, favourable


def run_policy(bounds, reveal, eps=0, h=0, prices=None, budget=inf, rule="cuts", order=None):
    """Run one audit and return its decision, spending and query trace.

    ``reveal(i)`` returns the exact value of vertex ``i`` and is called at most
    once per vertex. Every rule shares the same stopping test, so they differ
    only in which vertex they buy next:

    * ``"cuts"``: cheapest vertex of the cheapest optimistic certificate
      (Corollary 3), the policy of the protocol;
    * ``"rounds"``: freeze the same certificate and reveal every vertex in it
      before recomputing. Its trace records the cut and cost at round start;
    * ``"cheapest"``: cheapest unrevealed vertex, ties by index;
    * ``"order"``: first unrevealed vertex of ``order``;
    * ``"balance"``: two-sided rule of Proposition 10f. The *original* prices
      choose the cheapest possible refutation witness W (at most 2(h+1)
      vertices); a residual balance per vertex, lowered equally on W, decides
      which vertex of W to reveal (the first whose balance reaches zero).

    The audit accepts when the empty set is a certificate, declines as
    ``"impossible"`` when even favourable outcomes cannot certify, and as
    ``"budget"`` when the credit cannot cover the cheapest optimistic certificate or the
    next purchase prescribed by the rule.
    """
    bounds = list(bounds)
    prices = [1] * len(bounds) if prices is None else list(prices)
    residual = list(prices)  # used only by the balance rule
    spent, trace = 0, []
    while True:
        best = certificate(bounds, favourable(bounds), eps, h, prices)
        if best is None:
            return dict(accept=False, reason="impossible", spent=spent, trace=trace)
        cost, chosen, cut = best
        if not chosen:  # certified now; a zero-cost set of free vertices is not enough
            return dict(accept=True, reason="certified", cut=cut, spent=spent, trace=trace)
        if cost > budget - spent:
            return dict(accept=False, reason="budget", spent=spent, trace=trace)
        open_ = [i for i, (lo, hi) in enumerate(bounds) if lo != hi]
        if rule == "rounds":
            queries = chosen
        elif rule == "cuts":
            queries = chosen[:1]
        elif rule == "cheapest":
            queries = (min(open_, key=lambda v: (prices[v], v)),)
        elif rule == "order":
            queries = (next(v for v in order if bounds[v][0] != bounds[v][1]),)
        elif rule == "balance":
            found = cheapest_witness(bounds, eps, h, prices)  # original prices
            if found is None or not found[1]:
                raise RuntimeError("Undecided panel without a possible refutation witness")
            witness = found[1]
            delta = min(residual[v] for v in witness)
            for v in witness:
                residual[v] -= delta
            queries = (min(v for v in witness if residual[v] == 0),)
        else:
            raise ValueError(f"Unknown rule {rule!r}")
        for i in queries:
            if spent + prices[i] > budget:
                return dict(accept=False, reason="budget", spent=spent, trace=trace)
            value = reveal(i)
            lo, hi = bounds[i]
            if not lo <= value <= hi:
                raise ValueError("Revealed value outside its interval")
            bounds[i] = (value, value)
            spent += prices[i]
            useful = value - eps <= cut if i < len(bounds) // 2 else value >= cut
            trace.append(dict(vertex=i, value=value, optimistic_cost=cost, cut=cut, useful=useful))
