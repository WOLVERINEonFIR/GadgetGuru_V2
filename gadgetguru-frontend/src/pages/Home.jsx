import { Search, X } from "lucide-react";
import { useMemo, useState } from "react";
import Hero from "../components/Hero";
import ProductCard from "../components/ProductCard";
import ProductCardSkeleton from "../components/ProductCardSkeleton";
import RetryErrorCard from "../components/RetryErrorCard";
import { useGadgets } from "../hooks/useGadgets";

function Home() {
  const [visibleCount, setVisibleCount] = useState(8);
  const [searchTerm, setSearchTerm] = useState("");
  const { data: gadgets = [], loading, error, retry } = useGadgets({
    categories: ["Phones"],
  });
  const normalizedSearchTerm = searchTerm.trim().toLowerCase();
  const filteredGadgets = useMemo(() => {
    if (!normalizedSearchTerm) return gadgets;

    return gadgets.filter((gadget) =>
      [gadget.name, gadget.brand].some((value) =>
        String(value ?? "").toLowerCase().includes(normalizedSearchTerm)
      )
    );
  }, [gadgets, normalizedSearchTerm]);

  const updateSearchTerm = (value) => {
    setSearchTerm(value);
    setVisibleCount(8);
  };
  
  return (
    <div className="mx-auto flex max-w-[1600px] flex-col gap-12">
      <Hero />

      <section className="rounded-[2rem] border border-slate-200 bg-white px-8 py-8 shadow-sm">
        <div className="flex items-end justify-between gap-6">
          <div>
            <div className="text-sm font-semibold uppercase tracking-[0.24em] text-blue-600">Phone Catalog</div>
            <h2 className="mt-3 text-3xl font-extrabold tracking-tight text-slate-900">
              Browse phones by their listed specifications
            </h2>
            <p className="mt-3 max-w-2xl text-base leading-7 text-slate-500">
              Compare listed prices, core specifications, and available variants in one place.
            </p>
          </div>
          <div className="flex flex-wrap items-center justify-end gap-3">
          <div className="w-full sm:w-72">
          <div className="relative">
            <label htmlFor="catalog-search" className="sr-only">
              Search phones
            </label>

            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />

            <input
              id="catalog-search"
              type="search"
              value={searchTerm}
              onChange={(event) => updateSearchTerm(event.target.value)}
              placeholder="Search phones"
              className="h-10 w-full rounded-xl border border-slate-200 bg-white py-2 pl-10 pr-10 text-sm text-slate-700 outline-none transition placeholder:text-slate-400 focus:border-blue-500"
            />

            {searchTerm ? (
              <button
                type="button"
                onClick={() => updateSearchTerm("")}
                className="absolute right-2 top-1/2 flex h-7 w-7 -translate-y-1/2 items-center justify-center rounded-lg text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
                aria-label="Clear phone search"
              >
                <X className="h-4 w-4" />
              </button>
            ) : null}
          </div>

          <p className="mt-1 pl-3 text-xs text-slate-400">
            Fuzzy search coming soon
          </p>
        </div>
            <div className="rounded-full bg-blue-50 px-4 py-2 text-sm font-semibold text-blue-700">
              {loading
                ? "Showing ... phones"
                : normalizedSearchTerm
                  ? `${filteredGadgets.length} matching phones`
                  : `Showing ${filteredGadgets.length} phones`}
            </div>
          </div>
        </div>

        {error ? <div className="mt-8"><RetryErrorCard message={error} onRetry={retry} /></div> : null}

        {loading ? (
          <div className="mt-8 grid grid-cols-4 gap-6">
            <ProductCardSkeleton count={8} />
          </div>
        ) : (
          <>
            {normalizedSearchTerm && filteredGadgets.length === 0 && !error ? (
              <div className="mt-8 rounded-2xl border border-dashed border-slate-200 bg-slate-50 px-6 py-12 text-center text-slate-500">
                No phones match your search.
              </div>
            ) : (
              <div className="mt-8 grid grid-cols-4 gap-6">
                {filteredGadgets.slice(0, visibleCount).map((gadget) => (
                <ProductCard key={gadget.id} gadget={gadget} />
                ))}
              </div>
            )}

            {visibleCount < filteredGadgets.length ? (
              <div className="mt-8 flex justify-center">
                <button
                  type="button"
                  onClick={() => setVisibleCount((current) => current + 8)}
                  className="rounded-xl border border-slate-300 px-6 py-3 text-sm font-semibold text-slate-700 transition hover:-translate-y-1 hover:border-blue-500 hover:text-blue-700 hover:shadow-md"
                >
                  Load More
                </button>
              </div>
            ) : null}
          </>
        )}
      </section>
    </div>
  );
}

export default Home;
