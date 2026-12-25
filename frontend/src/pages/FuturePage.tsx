import { Construction } from "lucide-react";
import { Link } from "react-router-dom";

export function FuturePage({ name }: { name: string }) {
  return <><div className="page-heading"><div><div className="eyebrow">COMING LATER</div><h1>{name}</h1><p>This workspace area is planned for a future milestone.</p></div></div><section className="panel future-panel"><span className="empty-icon"><Construction size={22} /></span><h2>{name} is not available yet</h2><p>There is no {name.toLowerCase()} data or workflow in this release. You can continue managing services in the meantime.</p><Link className="button secondary" to="/services">Go to services</Link></section></>;
}
