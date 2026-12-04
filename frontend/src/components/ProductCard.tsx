import { useState } from "react";
import {
  formatCLP,
  gramsForAmount,
  minimumQuantity,
  productSubtotal,
} from "../api";
import { useCart } from "../cart/CartContext";
import { publicAsset } from "../publicAsset";
import type { Product } from "../types";

const productImages: Record<string, string> = {
  "ajo-en-escamas": "/images/products/ajo-en-escama.jpg",
  "almendras-enteras": "/images/products/almendras.jpg",
  "almendras-laminadas": "/images/products/almendras.jpg",
  "almendras-segunda": "/images/products/almendras.jpg",
  "h-almendras": "/images/products/almendras.jpg",
  "h-almendras-sp": "/images/products/almendras.jpg",
  "arroz-basmati": "/images/products/arroz-basmati.jpg",
  "avellana-chilena": "/images/products/avellana-chilena.jpg",
  "avellana-europea": "/images/products/avellana-europea.jpg",
  "avena-entera": "/images/products/avena.jpg",
  "avena-entera-sin-gluten": "/images/products/avena.jpg",
  "avena-instantanea": "/images/products/avena.jpg",
  "h-avena": "/images/products/avena.jpg",
  "castanas-de-caju": "/images/products/caju.jpg",
  "canela-entera": "/images/products/canela-rama.jpg",
  "damasco-turco": "/images/products/damasco-turco.jpg",
  "datiles-sc": "/images/products/datiles.jpg",
  "garbanzos-sin-piel": "/images/products/garbanzos.jpg",
  "bayas-de-goji": "/images/products/goji.jpg",
  "lentejas-rojas": "/images/products/lentejas-rojas.jpg",
  "mani-tostado-con-o-sin-sal": "/images/products/mani.jpg",
  maravilla: "/images/products/maravilla.jpg",
  "nueces-mariposa": "/images/products/nueces.jpg",
  pistachos: "/images/products/pistacho.jpg",
  "platano-chips": "/images/products/platano-chips.jpg",
  "poroto-berry": "/images/products/porotos.jpg",
  "poroto-blanco": "/images/products/porotos.jpg",
  "poroto-burro-tortola": "/images/products/porotos.jpg",
  "poroto-de-soja": "/images/products/porotos.jpg",
  "poroto-mung": "/images/products/poroto-mug.jpg",
  "poroto-negro": "/images/products/porotos.jpg",
  "quinua-blanca": "/images/products/quinoa.jpg",
  "quinua-mix": "/images/products/quinoa.jpg",
  "quinua-roja-y-negra": "/images/products/quinoa.jpg",
  "h-quinua": "/images/products/quinoa.jpg",
  "quinua-pop-endulzada": "/images/products/quinoa-pop.jpg",
  "quinua-pop-natural": "/images/products/quinoa-pop.jpg",
  "sal-de-mar": "/images/products/sal-de-mar.jpg",
  "sal-del-himalaya": "/images/products/sal-himalaya.jpg",
  zapallo: "/images/products/semilla-de-zapallo.jpg",
  "sesamo-blanco": "/images/products/sesamo.jpg",
  "te-chai": "/images/products/te-chai.jpg",
  "te-rooibos": "/images/products/te.jpg",
  "tomates-deshidratados": "/images/products/tomate-deshidratado.jpg",
};

type RetailPriceOption = { label: string; grams: number; price: string };

function retailPriceOptions(product: Product): RetailPriceOption[] {
  return [
    { label: "1 kg", grams: 1000, price: product.price },
    { label: "100 g", grams: 100, price: product.price_100g ?? "" },
    { label: "250 g", grams: 250, price: product.price_250g ?? "" },
    { label: "500 g", grams: 500, price: product.price_500g ?? "" },
  ].filter((option) => Boolean(option.price));
}

export function ProductCard({ product }: { product: Product }) {
  const { add } = useCart();
  const [quantity, setQuantity] = useState("");
  const [quantityMode, setQuantityMode] = useState<"grams" | "amount">("grams");
  const [added, setAdded] = useState(false);
  const quantityNumber = Number(quantity);
  const minimum = minimumQuantity(product);
  const weightedProduct = product.sale_unit === "kg";
  const pricesByFormat = weightedProduct ? retailPriceOptions(product) : [];
  const orderQuantity = weightedProduct
    ? quantityMode === "amount"
      ? gramsForAmount(product, quantityNumber)
      : quantityNumber
    : quantityNumber;
  const validQuantity =
    Number.isSafeInteger(orderQuantity) && orderQuantity >= minimum;
  const categoryImage: Record<string, string> = {
    aceites: "/images/despensa-completa.webp",
    endulzantes: "/images/producto-aceites-dulces.svg",
    "banados-en-chocolate-vegano": "/images/producto-chocolate.svg",
    "chocolate-vegano-y-mas": "/images/producto-chocolate.svg",
    "frutos-secos": "/images/producto-frutos-semillas.svg",
    "frutos-semi-secos": "/images/producto-frutos-semillas.svg",
    semillas: "/images/producto-frutos-semillas.svg",
    "cafe-te-y-especias": "/images/producto-especias-cereales.svg",
    cereales: "/images/producto-especias-cereales.svg",
    condimentos: "/images/producto-especias-cereales.svg",
    legumbres: "/images/producto-especias-cereales.svg",
    harinas: "/images/producto-especias-cereales.svg",
  };
  const placeholderImage =
    categoryImage[product.category.slug] ?? "/images/despensa-completa.webp";
  const image = product.image_url || productImages[product.slug];

  function addProduct() {
    if (!validQuantity) return;
    add(product, orderQuantity);
    setAdded(true);
    window.setTimeout(() => setAdded(false), 1800);
  }

  function chooseQuickQuantity(grams: number) {
    setQuantityMode("grams");
    setQuantity(String(grams));
  }

  function chooseQuantityMode(mode: "grams" | "amount") {
    setQuantityMode(mode);
    setQuantity("");
  }

  return (
    <article className="product-card">
      <div className="product-image">
        {image ? (
          <img
            src={publicAsset(image)}
            alt={product.name}
            loading="lazy"
            onError={(event) => {
              event.currentTarget.onerror = null;
              event.currentTarget.src = publicAsset("/images/despensa-completa.webp");
            }}
          />
        ) : (
          <img
            alt=""
            aria-hidden="true"
            className="product-placeholder-image"
            loading="lazy"
            src={publicAsset(placeholderImage)}
          />
        )}
        <span className="product-category">{product.category.name}</span>
      </div>
      <div className="product-copy">
        <h3>{product.name}</h3>
        <p>{product.description || "Producto disponible en el catálogo."}</p>
        <strong className={weightedProduct ? "product-price product-price-main" : "product-price"}>
          {weightedProduct ? (
            <>
              {formatCLP(product.price)} <small>por kg</small>
            </>
          ) : (
            <>
              {formatCLP(product.price)}{" "}
              <small>por {product.package_label || "unidad"}</small>
            </>
          )}
        </strong>
        {weightedProduct && (
          <div className="quantity-mode" aria-label="Cómo elegir la cantidad" role="group">
            <button
              aria-pressed={quantityMode === "grams"}
              className={quantityMode === "grams" ? "is-selected" : ""}
              onClick={() => chooseQuantityMode("grams")}
              type="button"
            >
              Por gramos
            </button>
            <button
              aria-pressed={quantityMode === "amount"}
              className={quantityMode === "amount" ? "is-selected" : ""}
              onClick={() => chooseQuantityMode("amount")}
              type="button"
            >
              Por dinero
            </button>
          </div>
        )}
        {weightedProduct && quantityMode === "grams" && (
          <div className="quick-quantities" aria-label={`Precios por formato para ${product.name}`}>
            {pricesByFormat.map(({ label, grams, price }) => (
              <button
                aria-pressed={quantity === String(grams)}
                className={quantity === String(grams) ? "is-selected" : ""}
                key={grams}
                onClick={() => chooseQuickQuantity(grams)}
                type="button"
              >
                {label} · {formatCLP(price)}
              </button>
            ))}
          </div>
        )}
        <div className="product-action">
          <label className="sr-only" htmlFor={`quantity-${product.id}`}>
            {weightedProduct
              ? quantityMode === "amount"
                ? "Monto en pesos"
                : "Cantidad en gramos"
              : "Cantidad de unidades"}{" "}
            de {product.name}
          </label>
          <input
            id={`quantity-${product.id}`}
            inputMode="numeric"
            min={quantityMode === "amount" && weightedProduct ? 1 : minimum}
            onChange={(event) => setQuantity(event.target.value)}
            placeholder={
              weightedProduct
                ? quantityMode === "amount"
                  ? "Monto en $"
                  : `Gramos (mín. ${minimum})`
                : "Unidades"
            }
            step="1"
            type="number"
            value={quantity}
          />
          <button className="button button-small" disabled={!validQuantity} onClick={addProduct} type="button">
            {added ? "Agregado" : "Agregar"}
          </button>
        </div>
        {weightedProduct && quantityMode === "amount" && (
          <p className="quantity-conversion" aria-live="polite">
            {orderQuantity >= minimum
              ? `Aproximadamente ${orderQuantity} g · ${formatCLP(productSubtotal(product, orderQuantity))}`
              : `El monto debe alcanzar el mínimo de ${minimum} g.`}
          </p>
        )}
      </div>
    </article>
  );
}
