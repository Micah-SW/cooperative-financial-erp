import React, { useEffect, useState, useCallback } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { propertiesApi } from '../api';
import {
  PropertyResponse,
  RentalIncomeCreate,
  RentalUnitCreate,
  RentalUnitResponse,
} from '../types';
import {
  Button,
  Card,
  CardHeader,
  CardTitle,
  CardContent,
  Badge,
  Modal,
  FormField,
  MoneyInput,
  MoneyDisplay,
  LoadingSpinner,
  Alert,
  DualDatePicker,
} from '../components/ui';
import {
  ArrowLeft,
  Plus,
  Receipt,
  ShieldCheck,
} from 'lucide-react';
import { getErrorMessage } from '../api/client';

export const PropertyDetailPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { user } = useAuth();
  const canManage =
    user?.role === 'ADMIN' || user?.role === 'OFFICER' || user?.role === 'TREASURER';

  const [property, setProperty] = useState<PropertyResponse | null>(null);
  const [units, setUnits] = useState<RentalUnitResponse[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Add Unit Modal State
  const [isUnitModalOpen, setIsUnitModalOpen] = useState(false);
  const [unitSubmitting, setUnitSubmitting] = useState(false);
  const [unitError, setUnitError] = useState<string | null>(null);
  const [unitForm, setUnitForm] = useState<RentalUnitCreate>({
    unit_number: '',
    unit_type: 'RETAIL_SHOP',
    floor_area_sqm: '45.00',
    monthly_rent: '15000.00',
    tenant_name: '',
    tenant_phone: '+251',
    is_occupied: false,
  });

  // Record Rent Modal State
  const [isRentModalOpen, setIsRentModalOpen] = useState(false);
  const [rentSubmitting, setRentSubmitting] = useState(false);
  const [rentError, setRentError] = useState<string | null>(null);
  const [rentSuccess, setRentSuccess] = useState<string | null>(null);
  const [rentForm, setRentForm] = useState<RentalIncomeCreate>({
    property_id: id || '',
    rental_unit_id: '',
    tenant_name: '',
    amount: '',
    payment_date: new Date().toISOString().split('T')[0],
    payment_method: 'BANK_DEPOSIT',
    bank_reference: '',
    period_label: 'Current Month',
    notes: '',
  });

  const loadPropertyData = useCallback(async () => {
    if (!id) return;
    setIsLoading(true);
    setError(null);
    try {
      const [prop, u] = await Promise.all([
        propertiesApi.getProperty(id),
        propertiesApi.listUnits(id),
      ]);
      setProperty(prop);
      setUnits(u);
      if (u.length > 0) {
        setRentForm((prev) => ({
          ...prev,
          property_id: id,
          rental_unit_id: u[0].id,
          tenant_name: u[0].tenant_name || '',
          amount: u[0].monthly_rent,
        }));
      }
    } catch (err: unknown) {
      setError(getErrorMessage(err));
    } finally {
      setIsLoading(false);
    }
  }, [id]);

  useEffect(() => {
    loadPropertyData();
  }, [loadPropertyData]);

  const handleCreateUnit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!id) return;
    setUnitSubmitting(true);
    setUnitError(null);
    try {
      await propertiesApi.createUnit(id, unitForm);
      setIsUnitModalOpen(false);
      setUnitForm({
        unit_number: '',
        unit_type: 'RETAIL_SHOP',
        floor_area_sqm: '45.00',
        monthly_rent: '15000.00',
        tenant_name: '',
        tenant_phone: '+251',
        is_occupied: false,
      });
      loadPropertyData();
    } catch (err: unknown) {
      setUnitError(getErrorMessage(err));
    } finally {
      setUnitSubmitting(false);
    }
  };

  const handleRecordRent = async (e: React.FormEvent) => {
    e.preventDefault();
    setRentSubmitting(true);
    setRentError(null);
    setRentSuccess(null);
    try {
      await propertiesApi.recordRentalIncome(rentForm);
      setRentSuccess('Rental income recorded and posted to Account 4020.');
      setTimeout(() => {
        setIsRentModalOpen(false);
        setRentSuccess(null);
      }, 1500);
    } catch (err: unknown) {
      setRentError(getErrorMessage(err));
    } finally {
      setRentSubmitting(false);
    }
  };

  const openRentModalForUnit = (u: RentalUnitResponse) => {
    setRentForm({
      property_id: id || '',
      rental_unit_id: u.id,
      tenant_name: u.tenant_name || '',
      amount: u.monthly_rent,
      payment_date: new Date().toISOString().split('T')[0],
      payment_method: 'BANK_DEPOSIT',
      bank_reference: `CBE-RENT-${u.unit_number}`,
      period_label: 'Current Month',
      notes: `Rent payment for unit ${u.unit_number}`,
    });
    setIsRentModalOpen(true);
  };

  if (isLoading) {
    return <LoadingSpinner size="lg" text="Loading commercial property and rental units..." />;
  }

  if (error || !property) {
    return (
      <div className="space-y-4">
        <Button variant="outline" onClick={() => navigate('/properties')} className="gap-2">
          <ArrowLeft className="h-4 w-4" /> Back to Properties
        </Button>
        <Alert variant="error">{error || 'Property not found.'}</Alert>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Navigation & Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <Button
            variant="outline"
            size="sm"
            onClick={() => navigate('/properties')}
            className="gap-1.5"
          >
            <ArrowLeft className="h-4 w-4" /> Back
          </Button>
          <div>
            <div className="flex items-center gap-3">
              <h1 className="text-2xl font-bold tracking-tight text-gray-900">
                {property.name}
              </h1>
              <Badge status={property.is_active ? 'ACTIVE' : 'SUSPENDED'} />
            </div>
            <p className="text-xs text-gray-500 mt-0.5">
              {property.address} • {property.property_type}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {canManage && (
            <>
              <Button
                variant="outline"
                className="gap-2"
                onClick={() => setIsUnitModalOpen(true)}
              >
                <Plus className="h-4 w-4" /> Add Unit
              </Button>
              <Button
                variant="primary"
                className="gap-2"
                onClick={() => setIsRentModalOpen(true)}
              >
                <Receipt className="h-4 w-4" /> Collect Rent (UBR-3)
              </Button>
            </>
          )}
        </div>
      </div>

      {/* Property Asset Overview Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
        <Card className="border-l-4 border-l-emerald-600 bg-white">
          <CardContent className="p-5">
            <span className="text-xs uppercase font-bold text-gray-500 tracking-wider">
              Asset Current Valuation
            </span>
            <div className="text-2xl font-bold font-mono text-gray-900 mt-2">
              <MoneyDisplay amount={property.current_valuation || property.acquisition_cost} />
            </div>
            <p className="text-xs text-gray-500 mt-1">
              Acquisition Cost: <MoneyDisplay amount={property.acquisition_cost} />
            </p>
          </CardContent>
        </Card>

        <Card className="border-l-4 border-l-sky-600 bg-white">
          <CardContent className="p-5">
            <span className="text-xs uppercase font-bold text-gray-500 tracking-wider">
              Occupancy Status
            </span>
            <div className="text-2xl font-bold font-mono text-gray-900 mt-2">
              {units.filter((u) => u.is_occupied).length} / {units.length} Occupied
            </div>
            <p className="text-xs text-sky-700 font-medium mt-1">
              Registered Commercial Rental Units
            </p>
          </CardContent>
        </Card>

        <Card className="border-l-4 border-l-indigo-600 bg-white">
          <CardContent className="p-5">
            <span className="text-xs uppercase font-bold text-gray-500 tracking-wider">
              Monthly Rent Roll (Potential)
            </span>
            <div className="text-2xl font-bold font-mono text-indigo-700 mt-2">
              <MoneyDisplay
                amount={units.reduce((acc, u) => acc + parseFloat(u.monthly_rent || '0'), 0)}
              />
            </div>
            <p className="text-xs text-emerald-600 font-medium mt-1 flex items-center gap-1">
              <ShieldCheck className="h-4 w-4" /> Account 4020 Union Commercial Revenue
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Commercial Rental Units Table */}
      <Card>
        <CardHeader>
          <CardTitle>Commercial Units & Tenant Leases ({units.length} Units)</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs text-gray-700">
              <thead className="bg-gray-50 uppercase font-semibold text-gray-600 border-b border-gray-200">
                <tr>
                  <th className="px-5 py-3">Unit #</th>
                  <th className="px-5 py-3">Type & Area</th>
                  <th className="px-5 py-3 text-right">Monthly Rent</th>
                  <th className="px-5 py-3 text-center">Occupancy</th>
                  <th className="px-5 py-3">Tenant Details</th>
                  <th className="px-5 py-3">Lease Expiry</th>
                  <th className="px-5 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100 font-mono">
                {units.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="px-5 py-8 text-center text-gray-400 font-sans">
                      No rental units configured for this commercial building.
                    </td>
                  </tr>
                ) : (
                  units.map((u) => (
                    <tr key={u.id} className="hover:bg-gray-50 font-sans">
                      <td className="px-5 py-3.5 font-mono font-bold text-gray-900">
                        Unit {u.unit_number}
                      </td>
                      <td className="px-5 py-3.5 text-xs text-gray-600">
                        {u.unit_type || 'Retail'} • {u.floor_area_sqm || '—'} m²
                      </td>
                      <td className="px-5 py-3.5 text-right font-mono font-bold text-emerald-700">
                        <MoneyDisplay amount={u.monthly_rent} />
                      </td>
                      <td className="px-5 py-3.5 text-center">
                        <Badge
                          variant={u.is_occupied ? 'success' : 'neutral'}
                          className="text-[10px]"
                        >
                          {u.is_occupied ? 'OCCUPIED' : 'VACANT'}
                        </Badge>
                      </td>
                      <td className="px-5 py-3.5 text-xs">
                        {u.tenant_name ? (
                          <div>
                            <span className="font-semibold text-gray-900 block">{u.tenant_name}</span>
                            <span className="font-mono text-gray-400 text-[11px]">{u.tenant_phone}</span>
                          </div>
                        ) : (
                          <span className="text-gray-400">—</span>
                        )}
                      </td>
                      <td className="px-5 py-3.5 text-xs text-gray-500 font-mono">
                        {u.lease_end || '—'}
                      </td>
                      <td className="px-5 py-3.5 text-right">
                        {canManage && (
                          <Button
                            size="sm"
                            variant="outline"
                            className="text-xs px-2 py-1"
                            onClick={() => openRentModalForUnit(u)}
                          >
                            Collect Rent
                          </Button>
                        )}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>

      {/* Add Unit Modal */}
      <Modal
        isOpen={isUnitModalOpen}
        onClose={() => setIsUnitModalOpen(false)}
        title="Add Commercial Rental Unit"
        maxWidth="md"
      >
        {unitError && <Alert variant="error" className="mb-4">{unitError}</Alert>}

        <form onSubmit={handleCreateUnit} className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <FormField label="Unit Number / Identifier" required>
              <input
                type="text"
                required
                value={unitForm.unit_number}
                onChange={(e) => setUnitForm({ ...unitForm, unit_number: e.target.value })}
                placeholder="e.g. 101"
                className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500 font-mono"
              />
            </FormField>

            <FormField label="Unit Type">
              <select
                value={unitForm.unit_type || 'RETAIL_SHOP'}
                onChange={(e) => setUnitForm({ ...unitForm, unit_type: e.target.value })}
                className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500"
              >
                <option value="RETAIL_SHOP">Retail Shop</option>
                <option value="OFFICE_SUITE">Office Suite</option>
                <option value="KIOSK">Kiosk / Stall</option>
                <option value="STORAGE">Storage Facility</option>
              </select>
            </FormField>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <FormField label="Floor Area (m²)">
              <input
                type="text"
                value={unitForm.floor_area_sqm || ''}
                onChange={(e) => setUnitForm({ ...unitForm, floor_area_sqm: e.target.value })}
                placeholder="45.0"
                className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500 font-mono"
              />
            </FormField>

            <FormField label="Monthly Rent (ETB)" required>
              <MoneyInput
                value={unitForm.monthly_rent}
                onChange={(val) => setUnitForm({ ...unitForm, monthly_rent: val })}
                required
              />
            </FormField>
          </div>

          <div className="border-t border-gray-100 pt-3 space-y-3">
            <h4 className="text-xs uppercase font-bold text-gray-500">Tenant & Lease Information (Optional)</h4>

            <FormField label="Tenant Name">
              <input
                type="text"
                value={unitForm.tenant_name || ''}
                onChange={(e) =>
                  setUnitForm({
                    ...unitForm,
                    tenant_name: e.target.value,
                    is_occupied: !!e.target.value.trim(),
                  })
                }
                placeholder="e.g. Kedija Hassen"
                className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500"
              />
            </FormField>

            <FormField label="Tenant Phone">
              <input
                type="text"
                value={unitForm.tenant_phone || ''}
                onChange={(e) => setUnitForm({ ...unitForm, tenant_phone: e.target.value })}
                placeholder="+251911..."
                className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500 font-mono"
              />
            </FormField>
          </div>

          <div className="flex items-center justify-end gap-3 pt-3 border-t border-gray-100">
            <Button
              type="button"
              variant="outline"
              onClick={() => setIsUnitModalOpen(false)}
            >
              Cancel
            </Button>
            <Button type="submit" variant="primary" isLoading={unitSubmitting}>
              Create Unit
            </Button>
          </div>
        </form>
      </Modal>

      {/* Record Rental Income Modal (UBR-3 Segregation) */}
      <Modal
        isOpen={isRentModalOpen}
        onClose={() => setIsRentModalOpen(false)}
        title="Record Commercial Rental Revenue (Account 4020)"
        maxWidth="md"
      >
        {rentError && <Alert variant="error" className="mb-4">{rentError}</Alert>}
        {rentSuccess && <Alert variant="success" className="mb-4">{rentSuccess}</Alert>}

        <form onSubmit={handleRecordRent} className="space-y-4">
          {/* UBR-3 Notice Banner */}
          <div className="p-3 bg-emerald-50 border border-emerald-200 rounded-lg text-xs text-emerald-950 flex items-start gap-2.5">
            <ShieldCheck className="h-5 w-5 text-emerald-700 shrink-0 mt-0.5" />
            <div>
              <p className="font-bold">UBR-3 Mandatory Accounting Constraint</p>
              <p className="mt-0.5">
                Commercial rental income is credited 100% to <strong>Account 4020 (Union Commercial Revenue)</strong>.
                Zero member dividends or member balances are credited.
              </p>
            </div>
          </div>

          <FormField label="Rental Unit" required>
            <select
              value={rentForm.rental_unit_id}
              onChange={(e) => {
                const u = units.find((x) => x.id === e.target.value);
                setRentForm({
                  ...rentForm,
                  rental_unit_id: e.target.value,
                  tenant_name: u?.tenant_name || rentForm.tenant_name,
                  amount: u?.monthly_rent || rentForm.amount,
                });
              }}
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500"
              required
            >
              {units.map((u) => (
                <option key={u.id} value={u.id}>
                  Unit {u.unit_number} ({u.tenant_name || 'Vacant'} - {u.monthly_rent} ETB)
                </option>
              ))}
            </select>
          </FormField>

          <FormField label="Tenant Name" required>
            <input
              type="text"
              required
              value={rentForm.tenant_name}
              onChange={(e) => setRentForm({ ...rentForm, tenant_name: e.target.value })}
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500"
            />
          </FormField>

          <FormField label="Rental Payment Amount (ETB)" required>
            <MoneyInput
              value={rentForm.amount}
              onChange={(val) => setRentForm({ ...rentForm, amount: val })}
              required
            />
          </FormField>

          <FormField label="Payment Date" required>
            <DualDatePicker
              value={rentForm.payment_date || ''}
              onChange={(d) => setRentForm({ ...rentForm, payment_date: d })}
            />
          </FormField>

          <FormField label="Bank Reference / Receipt #" required>
            <input
              type="text"
              required
              value={rentForm.bank_reference}
              onChange={(e) => setRentForm({ ...rentForm, bank_reference: e.target.value })}
              placeholder="e.g. CBE-DEP-RENT-101"
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500 font-mono"
            />
          </FormField>

          <FormField label="Period Label">
            <input
              type="text"
              value={rentForm.period_label || ''}
              onChange={(e) => setRentForm({ ...rentForm, period_label: e.target.value })}
              placeholder="e.g. Tikimt 2019 / October 2026"
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500"
            />
          </FormField>

          <div className="flex items-center justify-end gap-3 pt-3 border-t border-gray-100">
            <Button
              type="button"
              variant="outline"
              onClick={() => setIsRentModalOpen(false)}
            >
              Cancel
            </Button>
            <Button type="submit" variant="primary" isLoading={rentSubmitting}>
              Post to Account 4020
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
