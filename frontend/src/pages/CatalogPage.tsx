import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  CATALOG_REFRESH_INTERVAL_MS,
  fetchCategories,
  fetchProducts,
} from "../api";
import { sortCategories } from "../categoryOrder";
import { ProductCard } from "../components/ProductCard";
import type { Category, Product } from "../types";

export function CatalogPage() {
  const [searchParams] = useSearchParams();
  const spanishCollator = new Intl.Collator("es-CL", {
    numeric: true,
    sensitivity: "base",
  });
  const [products, setProducts] = useState<Product[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState(() => searchParams.get("categoria") ?? "");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    const refreshCatalog = () => Promise.all([fetchCategories(), fetchProducts()])
      .then(([nextCategories, nextProducts]) => {
        if (!active) return;
        setCategories(nextCategories);
        setProducts(nextProducts);
        setError("");
      })
      .catch((cause: unknown) => {
        if (active) {
          setError(cause instanceof Error ? cause.message : "No se pudo cargar el catálogo.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    refreshCatalog();
    const timer = window.setInterval(refreshCatalog, CATALOG_REFRESH_INTERVAL_MS);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, []);

  const visibleProducts = products
    .filter((product) => {
      const matchesText = product.name.toLocaleLowerCase("es").includes(search.toLocaleLowerCase("es"));
      return matchesText && (!category || product.category.slug === category);
    })
    .sort((left, right) => spanishCollator.compare(left.name, right.name));

  const sortedCategories = sortCategories(categories);
  const productGroups = sortedCategories
    .filter((item) => !category || item.slug === category)
    .map((item) => ({
      category: item,
      products: visibleProducts.filter((product) => product.category.slug === item.slug),
    }))
    .filter((group) => group.products.length > 0);

  return (
    <main className="page-main catalog-page">
      <section className="container catalog-hero" aria-labelledby="catalog-title">
        <div className="catalog-hero-copy">
          <span className="catalog-hero-kicker">Despensa natural · compra consciente</span>
          <h1 id="catalog-title">Encuentra tus favoritos.</h1>
          <p>Explora alimentos de calidad para una vida más natural. Filtra por categoría o busca directamente lo que necesitas.</p>
        </div>
        <div className="catalog-hero-card" aria-label={`${products.length} productos en ${categories.length} categorías`}>
          <span className="catalog-hero-mark" aria-hidden="true">✳</span>
          <strong>{products.length}</strong>
          <span>productos disponibles</span>
          <div><b>{categories.length}</b> categorías para explorar</div>
        </div>
      </section>
      <section className="container catalog-content">
        <div className="catalog-tools">
          <label className="search-field">
            <span aria-hidden="true">⌕</span>
            <span className="sr-only">Buscar productos</span>
            <input onChange={(event) => setSearch(event.target.value)} placeholder="Buscar un producto..." value={search} />
          </label>
          <label className="category-select">
            <span className="sr-only">Filtrar por categoría</span>
            <select onChange={(event) => setCategory(event.target.value)} value={category}>
              <option value="">Todas las categorías</option>
              {sortedCategories.map((item) => <option key={item.id} value={item.slug}>{item.name}</option>)}
            </select>
          </label>
        </div>
        {error && <div className="notice notice-error" role="alert">{error}</div>}
        {loading ? (
          <p className="empty-state">Cargando catálogo…</p>
        ) : visibleProducts.length ? (
          <div className="catalog-groups">
            {productGroups.map((group) => (
              <section className="catalog-group" key={group.category.id}>
                <div className="catalog-group-heading">
                  <h2>{group.category.name}</h2>
                  <span>{group.products.length} {group.products.length === 1 ? "producto" : "productos"}</span>
                </div>
                <div className="product-grid">
                  {group.products.map((product) => <ProductCard key={product.id} product={product} />)}
                </div>
              </section>
            ))}
          </div>
        ) : (
          <div className="empty-state">
            <span className="empty-art" aria-hidden="true">✳</span>
            <h2>{products.length ? "No encontramos productos" : "Aún no hay productos disponibles"}</h2>
            <p>{products.length ? "Prueba con otra búsqueda o categoría." : "En este momento no hay productos publicados. Vuelve a consultar más adelante."}</p>
          </div>
        )}
      </section>
    </main>
  );
}
