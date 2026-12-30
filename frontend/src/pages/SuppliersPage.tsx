import { type FormEvent, useState } from "react";
import { Link, Navigate, useNavigate, useParams } from "react-router";
import { errorText } from "../api/client";
import { useCanEdit, useDeleteSupplier, useSaveSupplier, useSuppliers } from "../api/hooks";
import type { Supplier } from "../api/types";
import { FormActions, FormError, LoadState, TextArea, TextField } from "../components/form";
import { useToast } from "../components/toastContext";
import { he } from "../i18n/he";
import { NotFoundPage } from "./PlaceholderPage";

export function SuppliersPage() {
  const { data, isError, refetch } = useSuppliers();
  const canEdit = useCanEdit();
  return (
    <div className="mx-auto max-w-4xl">
      <div className="mb-4 flex items-center justify-between gap-4">
        <h1 className="text-2xl font-bold text-brand-900">{he.suppliers.title}</h1>
        {canEdit && (
          <Link
            to="/suppliers/new"
            className="rounded-lg bg-brand-800 px-4 py-2.5 text-sm font-medium text-white hover:bg-brand-700"
          >
            {he.suppliers.add}
          </Link>
        )}
      </div>
      {!data && <LoadState isError={isError} onRetry={() => refetch()} />}
      {data?.length === 0 && <p className="text-stone-500">{he.suppliers.empty}</p>}
      <ul className="divide-y divide-stone-200">
        {data?.map((s) => (
          <li key={s.id} className="flex items-center justify-between gap-4 py-3">
            <div className="min-w-0">
              {canEdit ? (
                <Link to={`/suppliers/${s.id}`} className="font-medium text-brand-800 underline">
                  <bdi>{s.name}</bdi>
                </Link>
              ) : (
                <bdi className="font-medium">{s.name}</bdi>
              )}
              {s.contact_name && (
                <div className="text-sm text-stone-500">
                  <bdi>{s.contact_name}</bdi>
                </div>
              )}
            </div>
            <div className="flex shrink-0 flex-col items-end text-sm">
              {s.phone && (
                <a href={`tel:${s.phone}`} className="num py-1 text-brand-800">
                  {s.phone}
                </a>
              )}
              {s.email && (
                <a href={`mailto:${s.email}`} className="num py-1 text-stone-600">
                  {s.email}
                </a>
              )}
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function SupplierFormPage() {
  const { id } = useParams();
  const canEdit = useCanEdit();
  const { data, isError, refetch } = useSuppliers();
  if (!canEdit) return <Navigate to="/suppliers" replace />;
  if (!data) return <LoadState isError={isError} onRetry={() => refetch()} />;
  const supplier = id ? data.find((s) => s.id === id) : undefined;
  if (id && !supplier) return <NotFoundPage />;
  return <SupplierForm key={id ?? "new"} supplier={supplier} />;
}

function SupplierForm({ supplier }: { supplier?: Supplier }) {
  const navigate = useNavigate();
  const toast = useToast();
  const save = useSaveSupplier(supplier?.id);
  const remove = useDeleteSupplier();
  const [form, setForm] = useState({
    name: supplier?.name ?? "",
    contact_name: supplier?.contact_name ?? "",
    phone: supplier?.phone ?? "",
    email: supplier?.email ?? "",
    notes: supplier?.notes ?? "",
  });
  const [submitted, setSubmitted] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const set = (key: keyof typeof form) => (value: string) =>
    setForm((f) => ({ ...f, [key]: value }));
  const missingName = !form.name.trim();

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    setSubmitted(true);
    if (missingName) return;
    save.mutate(form, {
      onSuccess: () => {
        toast({ text: he.suppliers.saved });
        navigate("/suppliers");
      },
    });
  }

  function onRemove() {
    if (!supplier) return;
    if (!confirming) return setConfirming(true);
    remove.mutateAsync(supplier.id).then(
      () => {
        toast({ text: he.suppliers.removed });
        navigate("/suppliers");
      },
      (e: unknown) => {
        setConfirming(false);
        toast({ text: errorText(e), error: true });
      },
    );
  }

  return (
    <div className="mx-auto max-w-2xl">
      <h1 className="mb-4 text-2xl font-bold text-brand-900">
        {supplier ? he.suppliers.edit : he.suppliers.add}
      </h1>
      <form onSubmit={onSubmit} noValidate className="space-y-4">
        <TextField label={he.suppliers.name} value={form.name} onChange={set("name")} error={submitted && missingName ? he.common.required : undefined} maxLength={200} />
        <TextField label={he.suppliers.contact} value={form.contact_name} onChange={set("contact_name")} maxLength={200} />
        <TextField label={he.suppliers.phone} value={form.phone} onChange={set("phone")} type="tel" dir="ltr" maxLength={50} />
        <TextField label={he.suppliers.email} value={form.email} onChange={set("email")} type="email" dir="ltr" maxLength={320} />
        <TextArea label={he.suppliers.notes} value={form.notes} onChange={set("notes")} maxLength={5000} />
        {save.error && <FormError>{errorText(save.error)}</FormError>}
        <FormActions saving={save.isPending} onCancel={() => navigate("/suppliers")} />
      </form>
      {supplier && (
        <div className="mt-8 border-t border-stone-200 pt-4">
          <button
            type="button"
            onClick={onRemove}
            disabled={remove.isPending}
            className="min-h-10 font-medium text-red-700 underline disabled:opacity-60"
          >
            {confirming ? he.suppliers.confirmRemove : he.suppliers.remove}
          </button>
        </div>
      )}
    </div>
  );
}
