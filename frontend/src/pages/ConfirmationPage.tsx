import { useEffect, useMemo, useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { fetchStoreConfig, formatCLP } from "../api";
import type { CreatedOrder, StoreConfig } from "../types";

interface StoredOrder extends CreatedOrder {
  whatsappMessage: string;
  whatsappUrl?: string;
  whatsappError?: string;
  whatsappOpened?: boolean;
  lines: Array<{ name: string; quantity: number; unit: string }>;
  deliveryMode: "pickup" | "shipping";
}

const defaultStore: StoreConfig = {
  name: "Siempre Natural",
  tagline: "Alimentación consciente, a tu medida",
  whatsapp_number: "",
  pickup_address: "",
  business_hours: "",
  contact_email: "",
};

export function ConfirmationPage() {
  const { orderId } = useParams();
  const location = useLocation();
  const [store, setStore] = useState(defaultStore);
  const [configError, setConfigError] = useState("");
  const [copyFeedback, setCopyFeedback] = useState("");
  const order = useMemo<StoredOrder | null>(() => {
    const state = location.state as StoredOrder | null;
    return state?.id === orderId ? state : null;
  }, [location.state, orderId]);

  useEffect(() => {
    fetchStoreConfig()
      .then(setStore)
      .catch((cause: unknown) =>
        setConfigError(cause instanceof Error ? cause.message : "No se pudo consultar la configuración de WhatsApp."),
      );
  }, []);

  const whatsappUrl = order?.whatsappUrl || (order && store.whatsapp_number
    ? `https://wa.me/${store.whatsapp_number}?text=${encodeURIComponent(order.whatsappMessage)}`
    : "");
  const emailUrl = order && store.contact_email
    ? `mailto:${store.contact_email}?subject=${encodeURIComponent(
        `Pedido ${order.id} - ${store.name}`,
      )}&body=${encodeURIComponent(order.whatsappMessage)}`
    : "";

  async function copyOrderDetails() {
    if (!order) return;
    try {
      await navigator.clipboard.writeText(order.whatsappMessage);
      setCopyFeedback("Detalle copiado. Pégalo en un correo o mensaje.");
    } catch {
      setCopyFeedback(
        "No se pudo copiar automáticamente. Abre «Ver detalle» y cópialo manualmente.",
      );
    }
  }

  return (
    <main className="page-main">
      <section className="container confirmation-card">
        <span className="confirmation-check" aria-hidden="true">✓</span>
        <span className="section-kicker">Pedido registrado</span>
        <h1>Gracias por tu pedido</h1>
        <p>Tu pedido quedó registrado. La tienda confirmará disponibilidad y total por WhatsApp; después te enviará los datos para transferir. No realices la transferencia antes de recibir esa confirmación.</p>
        {order ? (
          <div className="confirmation-summary">
            <div><span>Número de pedido</span><strong>{order.id}</strong></div>
            <div><span>Total registrado</span><strong>{formatCLP(order.total)}</strong></div>
            <div><span>Preferencia de empaque</span><strong>{order.packaging_preference}</strong></div>
          </div>
        ) : (
          <p className="form-hint">Identificador del pedido: {orderId}. Los datos del pedido no se exponen en este enlace.</p>
        )}
        {order?.whatsappOpened && (
          <p className="notice notice-info">
            WhatsApp se abrió con el detalle del pedido. Presiona Enviar en
            WhatsApp para avisar a la tienda.
          </p>
        )}
        {order && whatsappUrl ? (
          <a className="button" href={whatsappUrl} rel="noreferrer" target="_blank">
            {order.whatsappOpened ? "Abrir WhatsApp nuevamente" : "Enviar pedido por WhatsApp"}
            <span aria-hidden="true"> ↗</span>
          </a>
        ) : order ? (
          <p className="notice notice-info">
            {order.whatsappError || configError || "El número comercial de WhatsApp aún no está configurado."}
            {" "}Tu pedido ya está registrado y disponible para la tienda.
          </p>
        ) : null}
        {order && (
          <section className="confirmation-alternatives">
            <h2>¿No puedes usar WhatsApp?</h2>
            <p>Envía el detalle por correo o cópialo para compartirlo por otro medio.</p>
            <div className="confirmation-actions">
              {emailUrl ? (
                <a className="button" href={emailUrl}>Enviar pedido por correo</a>
              ) : (
                <p className="form-hint">
                  El correo de contacto de la tienda no está configurado.
                </p>
              )}
              <button className="button button-small" onClick={copyOrderDetails} type="button">
                Copiar detalle del pedido
              </button>
            </div>
            {copyFeedback && <p className="form-hint" role="status">{copyFeedback}</p>}
            <details className="confirmation-copy-details">
              <summary>Ver detalle para copiar manualmente</summary>
              <textarea aria-label="Detalle del pedido" readOnly rows={8} value={order.whatsappMessage} />
            </details>
          </section>
        )}
        <Link className="text-link confirmation-link" to="/catalogo">Volver al catálogo</Link>
      </section>
    </main>
  );
}
