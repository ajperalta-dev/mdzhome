import React, { FormEvent, useCallback, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Home,
  Search,
  SlidersHorizontal,
  MapPin,
  BedDouble,
  Bath,
  Ruler,
  ExternalLink,
  RefreshCw,
  LogOut,
  X,
  ChevronLeft,
  ChevronRight,
  Check,
  AlertCircle,
  Clock,
  LockKeyhole,
  Building2,
} from "lucide-react";
import "./style.css";

type User = { username: string; csrf_token: string };
type Listing = {
  id: string;
  source: string;
  title: string;
  description: string;
  url: string;
  price: string | null;
  currency: string | null;
  property_type: string;
  municipality: string | null;
  locality: string | null;
  address: string | null;
  covered_area: string | null;
  total_area: string | null;
  land_area: string | null;
  bedrooms: number | null;
  bathrooms: number | null;
  parking: number | null;
  rooms: number | null;
  age: number | null;
  expenses: string | null;
  expenses_currency: string | null;
  photos: string[];
  quality_warnings: string[];
  first_seen_at: string;
  last_seen_at: string;
};
type Result = {
  items: Listing[];
  total: number;
  page: number;
  page_size: number;
};
type SourceResult = {
  source: string;
  complete: boolean;
  new: number;
  updated: number;
  found: number;
  pages: number;
  skipped: number;
  errors: string[];
};
type Run = {
  id: string;
  status: string;
  started_at: string;
  results: SourceResult[];
};
type Runs = { runs: Run[]; pending: { id: string; status: string }[] };
type FilterState = {
  operation: string;
  property_type: string;
  currency: string;
  min_price: string;
  max_price: string;
  min_bedrooms: string;
  min_area: string;
  max_area: string;
  source: string;
  municipality: string[];
  sort: string;
};
const emptyFilters: FilterState = {
  operation: "venta",
  property_type: "",
  currency: "USD",
  min_price: "",
  max_price: "",
  min_bedrooms: "",
  min_area: "",
  max_area: "",
  source: "",
  municipality: [],
  sort: "newest",
};
const zones = [
  "Capital",
  "Godoy Cruz",
  "Guaymallén",
  "Las Heras",
  "Luján de Cuyo",
  "Maipú",
];
const sources: Record<string, string> = {
  rem: "REM Real Estate",
  calle: "Calle Propiedades",
};
const kinds: Record<string, string> = {
  casa: "Casa",
  departamento: "Departamento",
  ph: "PH",
  terreno: "Terreno",
};
const statuses: Record<string, string> = {
  running: "Actualizando",
  complete: "Completa",
  partial: "Parcial",
  failed: "Con errores",
  interrupted: "Interrumpida",
  queued: "En espera",
};
const date = (value: string) =>
  new Intl.DateTimeFormat("es-AR", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "America/Argentina/Mendoza",
  }).format(new Date(value));
const amount = (value: string | null, currency: string | null) =>
  value !== null
    ? `${currency === "ARS" ? "$" : currency || ""} ${new Intl.NumberFormat("es-AR", { maximumFractionDigits: 0 }).format(Number(value))}`
    : "Consultar precio";
let csrf = "";
class APIError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}
async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(path, {
    ...options,
    credentials: "same-origin",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": csrf,
      ...options.headers,
    },
  });
  const body = await response.json();
  if (!response.ok)
    throw new APIError(
      response.status,
      typeof body.detail === "string"
        ? body.detail
        : "Revisá los datos e intentá nuevamente.",
    );
  return body;
}
function Brand() {
  return (
    <a className="brand" href="/" aria-label="MDZ Home, inicio">
      <span className="brand-icon">
        <Home size={23} />
      </span>
      <span>
        mdz<span className="brand-light">home</span>
        <small>UN LUGAR PARA VOS</small>
      </span>
    </a>
  );
}
function App() {
  const [user, setUser] = useState<User | null>(null),
    [checking, setChecking] = useState(true),
    [bootError, setBootError] = useState("");
  useEffect(() => {
    api<User>("/api/auth/me")
      .then((u) => {
        csrf = u.csrf_token;
        setUser(u);
      })
      .catch((e) => {
        if (e.status !== 401)
          setBootError(
            "No pudimos conectar con el servidor. Recargá la página.",
          );
      })
      .finally(() => setChecking(false));
  }, []);
  if (checking)
    return (
      <div className="center">
        <Brand />
        <p>Abriendo tu espacio…</p>
      </div>
    );
  if (bootError)
    return (
      <div className="center">
        <Brand />
        <p role="alert">{bootError}</p>
        <button onClick={() => location.reload()}>Reintentar</button>
      </div>
    );
  return user ? (
    <Dashboard
      user={user}
      signedOut={() => {
        csrf = "";
        setUser(null);
      }}
    />
  ) : (
    <Login
      signedIn={(u) => {
        csrf = u.csrf_token;
        setUser(u);
      }}
    />
  );
}
function Login({ signedIn }: { signedIn: (u: User) => void }) {
  const [username, setUsername] = useState(""),
    [password, setPassword] = useState(""),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      signedIn(
        await api<User>("/api/auth/login", {
          method: "POST",
          body: JSON.stringify({ username, password }),
        }),
      );
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="login-layout">
      <section className="login-story">
        <Brand />
        <div>
          <span className="eyebrow light">MENDOZA, TU PRÓXIMO CAPÍTULO</span>
          <h1>
            Un lugar donde
            <br />
            imaginar lo que viene.
          </h1>
          <p>
            Las propiedades que te interesan, reunidas en un espacio propio.
          </p>
          <div className="mountains" aria-hidden="true">
            <i />
            <i />
            <i />
          </div>
        </div>
        <small>
          Capital · Godoy Cruz · Guaymallén · Las Heras · Luján de Cuyo · Maipú
        </small>
      </section>
      <main className="login-form">
        <div className="mobile-brand">
          <Brand />
        </div>
        <div className="lock-icon">
          <LockKeyhole size={22} />
        </div>
        <span className="eyebrow">TU ESPACIO PRIVADO</span>
        <h2>Bienvenido a casa.</h2>
        <p>Ingresá para explorar propiedades del Gran Mendoza.</p>
        <form onSubmit={submit}>
          <label>
            Usuario
            <input
              autoComplete="username"
              required
              value={username}
              onChange={(e) => setUsername(e.target.value)}
            />
          </label>
          <label>
            Contraseña
            <input
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </label>
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          <button className="primary wide" disabled={busy}>
            {busy ? "Ingresando…" : "Ingresar a mi espacio"}
          </button>
        </form>
        <p className="private-note">
          <LockKeyhole size={14} /> Acceso personal. Sin registro público.
        </p>
      </main>
    </div>
  );
}
function Dashboard({ user, signedOut }: { user: User; signedOut: () => void }) {
  const [filters, setFilters] = useState<FilterState>(emptyFilters),
    [draft, setDraft] = useState<FilterState>(emptyFilters),
    [page, setPage] = useState(1),
    [result, setResult] = useState<Result | null>(null),
    [loading, setLoading] = useState(true),
    [error, setError] = useState(""),
    [runs, setRuns] = useState<Runs>({ runs: [], pending: [] }),
    [filtersOpen, setFiltersOpen] = useState(false),
    [statusOpen, setStatusOpen] = useState(false),
    [selected, setSelected] = useState<Listing | null>(null),
    [syncBusy, setSyncBusy] = useState(false),
    [notice, setNotice] = useState("");
  const handleError = useCallback(
    (e: unknown) => {
      if (e instanceof APIError && e.status === 401) signedOut();
      else setError((e as Error).message);
    },
    [signedOut],
  );
  // Mantener la referencia del callback de sesión fuera de las dependencias de polling.
  const loadRuns = async () => {
    try {
      setRuns(await api<Runs>("/api/runs"));
    } catch (e) {
      handleError(e);
    }
  };
  useEffect(() => {
    let current = true;
    setLoading(true);
    setError("");
    const q = new URLSearchParams({ page: String(page) });
    Object.entries(filters).forEach(([k, v]) =>
      Array.isArray(v) ? v.forEach((x) => q.append(k, x)) : v && q.set(k, v),
    );
    api<Result>(`/api/listings?${q}`)
      .then((r) => {
        if (current) setResult(r);
      })
      .catch((e) => {
        if (current) {
          setResult(null);
          handleError(e);
        }
      })
      .finally(() => {
        if (current) setLoading(false);
      });
    return () => {
      current = false;
    };
  }, [filters, page]);
  useEffect(() => {
    loadRuns();
    const timer = setInterval(loadRuns, 5000);
    return () => clearInterval(timer);
  }, []);
  const lastFinished = runs.runs.find((r) => r.status !== "running");
  useEffect(() => {
    if (lastFinished) {
      setFilters((f) => ({ ...f }));
    }
  }, [lastFinished?.id, lastFinished?.status]);
  async function sync() {
    setSyncBusy(true);
    setNotice("");
    try {
      await api("/api/sync", { method: "POST" });
      setNotice(
        "Actualización solicitada. Podés seguir buscando mientras el worker trabaja.",
      );
      await loadRuns();
    } catch (e) {
      handleError(e);
    } finally {
      setSyncBusy(false);
    }
  }
  async function logout() {
    try {
      await api("/api/auth/logout", { method: "POST" });
      signedOut();
    } catch (e) {
      handleError(e);
    }
  }
  const active = runs.pending.length > 0 || runs.runs[0]?.status === "running";
  const count = Object.entries(filters).filter(
    ([k, v]) =>
      !["operation", "currency", "sort"].includes(k) &&
      (Array.isArray(v) ? v.length : !!v),
  ).length;
  const change = (key: keyof FilterState, value: string | string[]) =>
    setDraft((d) => ({ ...d, [key]: value }));
  const apply = (e: FormEvent) => {
    e.preventDefault();
    setFilters({ ...draft });
    setPage(1);
    setFiltersOpen(false);
  };
  return (
    <>
      <header className="topbar">
        <div className="topbar-inner">
          <Brand />
          <span className="nav-current">
            <Search size={16} /> Explorar propiedades
          </span>
          <div className="account">
            <span>{user.username}</span>
            <button
              className="icon-button"
              title="Cerrar sesión"
              aria-label="Cerrar sesión"
              onClick={logout}
            >
              <LogOut size={19} />
            </button>
          </div>
        </div>
      </header>
      <main className="shell">
        <section className="intro">
          <div>
            <span className="eyebrow">TU BÚSQUEDA, EN UN SOLO LUGAR</span>
            <h1>Encontrá tu próximo lugar.</h1>
            <p>
              Casas y departamentos del Gran Mendoza, sin ir de portal en
              portal.
            </p>
          </div>
          <button
            className="update-button"
            disabled={syncBusy || active}
            onClick={sync}
          >
            <RefreshCw size={17} className={active ? "spinning" : ""} />
            {active ? "Actualizando…" : "Actualizar publicaciones"}
          </button>
        </section>
        <div className="source-strip">
          <span>
            <Building2 size={16} /> REM Real Estate + Calle Propiedades
          </span>
          <button onClick={() => setStatusOpen(true)}>
            <Clock size={14} />
            {lastFinished
              ? `Última corrida: ${date(lastFinished.started_at)}`
              : "Todavía no hay actualizaciones"}
            <span className="text-link">Ver estado</span>
          </button>
        </div>
        {notice && (
          <div className="notice" role="status">
            <Check size={18} />
            {notice}
            <button aria-label="Cerrar aviso" onClick={() => setNotice("")}>
              <X size={16} />
            </button>
          </div>
        )}
        <div className="workspace">
          <aside
            className={`filters ${filtersOpen ? "open" : ""}`}
            aria-label="Filtros"
          >
            <div className="filter-title">
              <h2>
                <SlidersHorizontal size={18} /> Tu búsqueda
              </h2>
              <button
                className="mobile-only icon-button"
                aria-label="Cerrar filtros"
                onClick={() => setFiltersOpen(false)}
              >
                <X size={20} />
              </button>
            </div>
            <form onSubmit={apply}>
              <label>
                Operación
                <select
                  value={draft.operation}
                  onChange={(e) => change("operation", e.target.value)}
                >
                  <option value="venta">Comprar</option>
                  <option value="alquiler">Alquilar</option>
                </select>
              </label>
              <label>
                Tipo de propiedad
                <select
                  value={draft.property_type}
                  onChange={(e) => change("property_type", e.target.value)}
                >
                  <option value="">Todos los tipos</option>
                  {Object.entries(kinds).map(([v, l]) => (
                    <option key={v} value={v}>
                      {l}
                    </option>
                  ))}
                </select>
              </label>
              <fieldset>
                <legend>¿En qué zona?</legend>
                <div className="zone-options">
                  {zones.map((z) => (
                    <label key={z} className="checkbox">
                      <input
                        type="checkbox"
                        checked={draft.municipality.includes(z)}
                        onChange={(e) =>
                          change(
                            "municipality",
                            e.target.checked
                              ? [...draft.municipality, z]
                              : draft.municipality.filter((v) => v !== z),
                          )
                        }
                      />
                      {z}
                    </label>
                  ))}
                </div>
              </fieldset>
              <fieldset>
                <legend>Precio</legend>
                <div className="currency-toggle">
                  {["USD", "ARS"].map((c) => (
                    <button
                      type="button"
                      aria-pressed={draft.currency === c}
                      className={draft.currency === c ? "chosen" : ""}
                      key={c}
                      onClick={() => change("currency", c)}
                    >
                      {c === "USD" ? "Dólares · USD" : "Pesos · ARS"}
                    </button>
                  ))}
                </div>
                <div className="range">
                  <label className="small-label">
                    Desde
                    <input
                      aria-label="Precio desde"
                      type="number"
                      min="0"
                      placeholder="Sin mínimo"
                      value={draft.min_price}
                      onChange={(e) => change("min_price", e.target.value)}
                    />
                  </label>
                  <label className="small-label">
                    Hasta
                    <input
                      aria-label="Precio hasta"
                      type="number"
                      min={draft.min_price || "0"}
                      placeholder="Sin máximo"
                      value={draft.max_price}
                      onChange={(e) => change("max_price", e.target.value)}
                    />
                  </label>
                </div>
              </fieldset>
              <label>
                Dormitorios
                <select
                  value={draft.min_bedrooms}
                  onChange={(e) => change("min_bedrooms", e.target.value)}
                >
                  <option value="">Cualquier cantidad</option>
                  {[1, 2, 3, 4, 5].map((n) => (
                    <option value={n} key={n}>
                      {n} o más
                    </option>
                  ))}
                </select>
              </label>
              <fieldset>
                <legend>Superficie cubierta · m²</legend>
                <div className="range">
                  <label className="small-label">
                    Desde
                    <input
                      type="number"
                      min="0"
                      placeholder="Sin mínimo"
                      value={draft.min_area}
                      onChange={(e) => change("min_area", e.target.value)}
                    />
                  </label>
                  <label className="small-label">
                    Hasta
                    <input
                      type="number"
                      min={draft.min_area || "0"}
                      placeholder="Sin máximo"
                      value={draft.max_area}
                      onChange={(e) => change("max_area", e.target.value)}
                    />
                  </label>
                </div>
              </fieldset>
              <label>
                Fuente
                <select
                  value={draft.source}
                  onChange={(e) => change("source", e.target.value)}
                >
                  <option value="">Todas las fuentes</option>
                  {Object.entries(sources).map(([v, l]) => (
                    <option key={v} value={v}>
                      {l}
                    </option>
                  ))}
                </select>
              </label>
              <button className="primary wide">
                <Search size={16} /> Buscar propiedades
              </button>
              <button
                type="button"
                className="reset"
                onClick={() => {
                  setDraft(emptyFilters);
                  setFilters(emptyFilters);
                  setPage(1);
                  setFiltersOpen(false);
                }}
              >
                Limpiar filtros
              </button>
            </form>
            <p className="filter-note">
              Los precios conservan la moneda original. Este MVP releva
              publicaciones de venta.
            </p>
          </aside>
          <section className="results" aria-label="Resultados">
            <div className="results-heading">
              <div>
                <h2>
                  {loading ? "Buscando…" : `${result?.total ?? 0} ${result?.total === 1 ? "propiedad" : "propiedades"}`}
                </h2>
                <p>
                  {filters.municipality.length
                    ? filters.municipality.join(" · ")
                    : "En el Gran Mendoza"}{" "}
                  · {filters.currency}
                </p>
              </div>
              <div className="result-controls">
                <button
                  className="mobile-only filter-trigger"
                  onClick={() => setFiltersOpen(true)}
                >
                  <SlidersHorizontal size={17} /> Filtros{" "}
                  {count > 0 && `(${count})`}
                </button>
                <label className="sort-label">
                  Ordenar por
                  <select
                    aria-label="Ordenar por"
                    value={filters.sort}
                    onChange={(e) => {
                      setFilters((f) => ({ ...f, sort: e.target.value }));
                      setDraft((d) => ({ ...d, sort: e.target.value }));
                      setPage(1);
                    }}
                  >
                    <option value="newest">Más recientes</option>
                    <option value="price_asc">Menor precio</option>
                    <option value="price_desc">Mayor precio</option>
                    <option value="area_desc">Mayor superficie</option>
                  </select>
                </label>
              </div>
            </div>
            {error && (
              <div className="error" role="alert">
                <AlertCircle size={18} />
                {error}
              </div>
            )}
            {loading ? (
              <div
                className="loading-cards"
                role="status"
                aria-label="Cargando propiedades"
              >
                {[1, 2, 3].map((n) => (
                  <div className="skeleton" key={n} />
                ))}
              </div>
            ) : result?.items.length ? (
              <div className="listing-list">
                {result.items.map((item) => (
                  <ListingCard
                    key={item.id}
                    item={item}
                    open={() => setSelected(item)}
                  />
                ))}
              </div>
            ) : (
              <div className="empty">
                <div className="empty-icon">
                  <Home size={30} />
                </div>
                <h3>
                  {runs.runs.length
                    ? "No encontramos propiedades con estos filtros."
                    : "Tu próxima búsqueda empieza acá."}
                </h3>
                <p>
                  {runs.runs.length
                    ? "Probá ampliar la zona, el precio o el tipo de propiedad."
                    : "Actualizá las publicaciones para reunir las propiedades de ambas fuentes."}
                </p>
                {!runs.runs.length && (
                  <button
                    className="primary"
                    onClick={sync}
                    disabled={active || syncBusy}
                  >
                    <RefreshCw size={16} />{" "}
                    {active ? "Actualización en curso" : "Traer publicaciones"}
                  </button>
                )}
              </div>
            )}
            {result && result.total > result.page_size && (
              <nav className="pagination" aria-label="Páginas">
                <button
                  disabled={page === 1 || loading}
                  onClick={() => {
                    setPage((p) => p - 1);
                    window.scrollTo({ top: 0, behavior: "smooth" });
                  }}
                >
                  <ChevronLeft size={17} /> Anterior
                </button>
                <span>
                  {page} / {Math.ceil(result.total / result.page_size)}
                </span>
                <button
                  disabled={page * result.page_size >= result.total || loading}
                  onClick={() => {
                    setPage((p) => p + 1);
                    window.scrollTo({ top: 0, behavior: "smooth" });
                  }}
                >
                  Siguiente <ChevronRight size={17} />
                </button>
              </nav>
            )}
            <p className="results-note">
              Información publicada por cada fuente. Confirmá precio, medidas y
              disponibilidad antes de visitar.
            </p>
          </section>
        </div>
        <footer>
          mdzhome <span>Hecho para encontrar tu lugar en Mendoza.</span>
          <LockKeyhole size={13} /> Espacio privado
        </footer>
      </main>
      {filtersOpen && (
        <button
          className="filter-backdrop"
          aria-label="Cerrar filtros"
          onClick={() => setFiltersOpen(false)}
        />
      )}{" "}
      {statusOpen && (
        <Modal
          title="Estado de las actualizaciones"
          close={() => setStatusOpen(false)}
        >
          {runs.pending.length > 0 && (
            <p className="notice">
              Hay una actualización en espera o en curso. Si no avanza, verificá
              que el worker esté ejecutándose.
            </p>
          )}
          {!runs.runs.length && (
            <p>Todavía no se ejecutaron actualizaciones.</p>
          )}
          {runs.runs.map((r) => (
            <section className="run" key={r.id}>
              <div>
                <strong>{date(r.started_at)}</strong>
                <span className={`run-status ${r.status}`}>
                  {statuses[r.status] || r.status}
                </span>
              </div>
              {r.results.map((s) => (
                <div className="source-result" key={s.source}>
                  <b>{sources[s.source] || s.source}</b>
                  <p>
                    {s.new} nuevas · {s.updated} modificadas · {s.found}{" "}
                    relevadas · {s.pages} páginas
                  </p>
                  {!s.complete && <p className="warning">Cobertura parcial</p>}
                  {s.errors.map((e, i) => (
                    <p className="error" key={i}>
                      {e}
                    </p>
                  ))}
                </div>
              ))}
            </section>
          ))}
        </Modal>
      )}
      {selected && (
        <Modal title={selected.title} close={() => setSelected(null)}>
          <Photo item={selected} />
          <div className="detail-price">
            {amount(selected.price, selected.currency)}
          </div>
          <p>
            <MapPin size={16} /> {selected.address || selected.locality} ·{" "}
            {selected.municipality}
          </p>
          <Specs item={selected} />
          <dl className="detail-data">
            {[
              ["Tipo", kinds[selected.property_type]],
              [
                "Superficie total",
                selected.total_area && `${selected.total_area} m²`,
              ],
              ["Terreno", selected.land_area && `${selected.land_area} m²`],
              ["Ambientes", selected.rooms],
              ["Cocheras", selected.parking],
              [
                "Antigüedad",
                selected.age !== null ? `${selected.age} años` : null,
              ],
              [
                "Expensas",
                selected.expenses !== null
                  ? amount(selected.expenses, selected.expenses_currency)
                  : null,
              ],
            ]
              .filter(([, v]) => v !== null && v !== undefined)
              .map(([k, v]) => (
                <div key={String(k)}>
                  <dt>{k}</dt>
                  <dd>{v}</dd>
                </div>
              ))}
          </dl>
          {selected.quality_warnings.map((w) => (
            <p key={w} className="warning">
              {w}
            </p>
          ))}
          <h3>Sobre esta propiedad</h3>
          <p className="description">
            {selected.description || "La fuente no incluye descripción."}
          </p>
          <p className="muted">
            Detectada: {date(selected.first_seen_at)} · Última observación:{" "}
            {date(selected.last_seen_at)}
          </p>
          <a
            className="primary"
            href={selected.url}
            target="_blank"
            rel="noopener noreferrer"
          >
            Ver en {sources[selected.source]} <ExternalLink size={16} />
          </a>
        </Modal>
      )}
    </>
  );
}
function Photo({ item }: { item: Listing }) {
  const [failed, setFailed] = useState(false);
  return item.photos[0] && !failed ? (
    <img
      className="property-photo"
      src={item.photos[0]}
      alt={item.title}
      loading="lazy"
      decoding="async"
      onError={() => setFailed(true)}
    />
  ) : (
    <div className="photo-placeholder">
      <Home size={36} />
      <span>Sin foto disponible</span>
    </div>
  );
}
function Specs({ item }: { item: Listing }) {
  return (
    <div className="specs">
      {item.bedrooms !== null && (
        <span>
          <BedDouble size={17} />
          {item.bedrooms} dorm.
        </span>
      )}
      {item.bathrooms !== null && (
        <span>
          <Bath size={17} />
          {item.bathrooms} {item.bathrooms === 1 ? "baño" : "baños"}
        </span>
      )}
      {item.covered_area !== null && (
        <span>
          <Ruler size={17} />
          {Number(item.covered_area).toLocaleString("es-AR")} m² cub.
        </span>
      )}
    </div>
  );
}
function ListingCard({ item, open }: { item: Listing; open: () => void }) {
  const fresh =
    Date.now() - new Date(item.first_seen_at).getTime() < 48 * 3600 * 1000;
  return (
    <article className="listing-card">
      <button
        className="photo-button"
        onClick={open}
        aria-label={`Ver detalles de ${item.title}`}
      >
        <Photo item={item} />
        {fresh && <span className="new-badge">Nueva</span>}
      </button>
      <div className="listing-body">
        <div className="card-top">
          <span className="kind-label">
            {kinds[item.property_type]} · Venta
          </span>
          <span className="source-name">{sources[item.source]}</span>
        </div>
        <div className="price">{amount(item.price, item.currency)}</div>
        <h3>
          <button onClick={open}>{item.title}</button>
        </h3>
        <p className="location">
          <MapPin size={15} />
          {item.municipality}
        </p>
        <Specs item={item} />
        <div className="card-bottom">
          <span>Detectada {date(item.first_seen_at)}</span>
          <a href={item.url} target="_blank" rel="noopener noreferrer">
            Ver publicación <ExternalLink size={14} />
          </a>
        </div>
      </div>
    </article>
  );
}
function Modal({
  title,
  close,
  children,
}: {
  title: string;
  close: () => void;
  children: React.ReactNode;
}) {
  const ref = React.useRef<HTMLDialogElement>(null);
  const titleId = React.useId();
  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      dialog?.close();
      document.body.style.overflow = previous;
    };
  }, []);
  return (
    <dialog
      ref={ref}
      className="modal"
      aria-labelledby={titleId}
      onCancel={close}
      onClick={(e) => {
        if (e.target === e.currentTarget) close();
      }}
    >
      <div className="modal-header">
        <h2 id={titleId}>{title}</h2>
        <button
          autoFocus
          className="icon-button"
          aria-label="Cerrar"
          onClick={close}
        >
          <X size={22} />
        </button>
      </div>
      <div className="modal-body">{children}</div>
    </dialog>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
