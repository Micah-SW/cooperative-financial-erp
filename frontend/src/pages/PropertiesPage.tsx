import { useLanguage } from '../context/LanguageContext';
import React, { useEffect, useState, useCallback, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { propertiesApi } from '../api';
import { PropertyCreate, PropertyResponse } from '../types';
import {
  Button,
  Card,
  CardHeader,
  CardTitle,
  CardContent,
  Badge,
  Modal,
  KpiCard,
  FormField,
  MoneyInput,
  MoneyDisplay,
  LoadingSpinner,
  Alert,
} from '../components/ui';
import { Building2, Plus, ArrowRight, ShieldCheck } from 'lucide-react';
import { getErrorMessage } from '../api/client';
import { formatMoney } from '../utils/currency';

export const PropertiesPage: React.FC = () => {
  const { language } = useLanguage();
  const navigate = useNavigate();
  const { user } = useAuth();
  const canManage =
    user?.role === 'ADMIN' || user?.role === 'OFFICER' || user?.role === 'TREASURER';

  const [properties, setProperties] = useState<PropertyResponse[]>([]);

  const kpis = useMemo(() => {
    const totalUnits = properties.reduce((acc, curr) => acc + (curr.total_units || 0), 0);
    const totalValue = properties.reduce((acc, curr) => acc + (parseFloat(curr.acquisition_cost || '0') || 0), 0);

    return {
      totalProperties: properties.length,
      totalUnits,
      totalValue: totalValue.toFixed(2),
    };
  }, [properties]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Add Property Modal State
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [modalError, setModalError] = useState<string | null>(null);
  const [formData, setFormData] = useState<PropertyCreate>({
    name: '',
    address: '',
    property_type: 'COMMERCIAL_BUILDING',
    total_units: 10,
    acquisition_cost: '',
    notes: '',
  });

  const loadProperties = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const res = await propertiesApi.listProperties({ per_page: 50 });
      setProperties(res.items);
    } catch (err: unknown) {
      setError(getErrorMessage(err));
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    loadProperties();
  }, [loadProperties]);

  const handleCreateProperty = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSubmitting(true);
    setModalError(null);
    try {
      await propertiesApi.createProperty(formData);
      setIsModalOpen(false);
      setFormData({
        name: '',
        address: '',
        property_type: 'COMMERCIAL_BUILDING',
        total_units: 10,
        acquisition_cost: '',
        notes: '',
      });
      loadProperties();
    } catch (err: unknown) {
      setModalError(getErrorMessage(err));
    } finally {
      setIsSubmitting(false);
    }
  };

  if (isLoading) {
    return <LoadingSpinner size="lg" text="Loading commercial property portfolio..." />;
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-gray-900 flex items-center gap-2">
            <Building2 className="h-6 w-6 text-emerald-600" />
            {language === 'am' ? 'ንብረቶች' : 'Properties'}
          </h1>
          <p className="text-sm text-gray-500 mt-1">
            {language === 'am' ? 'በእያንዳንዱ ሕንፃ የተከራዩና ክፍት ቦታዎችን ይመልከቱ።' : 'Review occupancy and available units across buildings.'}
          </p>
        </div>

        {canManage && (
          <Button
            variant="primary"
            onClick={() => setIsModalOpen(true)}
            className="gap-2"
          >
            <Plus className="h-4 w-4" />
            Add Commercial Property
          </Button>
        )}
      </div>

      {error && <Alert variant="error">{error}</Alert>}

      {/* Institutional KPI Strip */}
      <div className="metrics grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          title="Total Commercial Properties"
          value={kpis.totalProperties}
          icon={Building2}
          variant="default"
          subtitle="Real estate holdings"
        />
        <KpiCard
          title="Commercial Rental Units"
          value={kpis.totalUnits}
          icon={Building2}
          variant="primary"
          subtitle="Shops, booths, and offices"
        />
        <KpiCard
          title="Portfolio Acquisition Cost"
          value={formatMoney(kpis.totalValue)}
          icon={ShieldCheck}
          variant="default"
          subtitle="GL 1500 real estate asset"
        />
        <KpiCard
          title="Revenue Mandate (UBR-3)"
          value="100% Union"
          icon={ShieldCheck}
          variant="success"
          subtitle="Zero member dividends"
        />
      </div>


      {/* UBR-3 Callout Banner */}
      <div className="p-4 bg-emerald-50 border border-emerald-200 rounded-xl flex items-start gap-3 text-xs text-emerald-950">
        <ShieldCheck className="h-5 w-5 text-emerald-700 shrink-0 mt-0.5" />
        <div>
          <p className="font-bold text-sm text-emerald-900">
            UBR-3 Statutory Compliance Notice:
          </p>
          <p className="mt-0.5 leading-relaxed">
            All commercial property rental revenue is posted 100% to <strong>Account 4020 (Commercial Rental Revenue)</strong>.
            In strict compliance with statutory bylaws, commercial income cannot be paid out as member dividends or credited to individual member savings accounts.
          </p>
        </div>
      </div>

      {/* Properties Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {properties.length === 0 ? (
          <div className="col-span-full py-12 text-center text-gray-400 bg-white rounded-xl border border-gray-200">
            No commercial properties currently registered.
          </div>
        ) : (
          properties.map((prop) => (
            <Card key={prop.id} className="hover:border-emerald-500 transition-colors">
              <CardHeader>
                <div>
                  <CardTitle className="text-lg">{prop.name}</CardTitle>
                  <span className="text-xs text-gray-500 block mt-0.5">{prop.address}</span>
                </div>
                <Badge status={prop.is_active ? 'ACTIVE' : 'SUSPENDED'} />
              </CardHeader>
              <CardContent className="space-y-3">
                <div className="grid grid-cols-2 gap-2 text-xs">
                  <div>
                    <span className="text-gray-500 block">Total Rental Units</span>
                    <span className="font-semibold text-gray-900 text-sm">{prop.total_units} Units</span>
                  </div>
                  <div>
                    <span className="text-gray-500 block">Property Type</span>
                    <span className="font-semibold text-gray-900">{prop.property_type}</span>
                  </div>
                </div>

                <div className="pt-2 border-t border-gray-100 flex items-center justify-between text-xs">
                  <div>
                    <span className="text-gray-500 block">Current Asset Valuation</span>
                    <span className="font-mono font-bold text-emerald-800 text-sm">
                      <MoneyDisplay amount={prop.current_valuation || prop.acquisition_cost} />
                    </span>
                  </div>
                  <Button
                    size="sm"
                    variant="outline"
                    className="gap-1 text-xs"
                    onClick={() => navigate(`/properties/${prop.id}`)}
                  >
                    Units & Rent <ArrowRight className="h-3.5 w-3.5" />
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))
        )}
      </div>

      {/* Add Property Modal */}
      <Modal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        title="Register Commercial Real Estate Asset"
        maxWidth="md"
      >
        {modalError && <Alert variant="error" className="mb-4">{modalError}</Alert>}

        <form onSubmit={handleCreateProperty} className="space-y-4">
          <FormField label="Property Name" required>
            <input
              type="text"
              required
              value={formData.name}
              onChange={(e) => setFormData({ ...formData, name: e.target.value })}
              placeholder="e.g. Commercial Mall - Building Block A"
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500"
            />
          </FormField>

          <FormField label="Physical Address / Woreda" required>
            <input
              type="text"
              required
              value={formData.address}
              onChange={(e) => setFormData({ ...formData, address: e.target.value })}
              placeholder="e.g. Bole Medhanialem Commercial Corridor, Addis Ababa"
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500"
            />
          </FormField>

          <div className="grid grid-cols-2 gap-4">
            <FormField label="Total Units">
              <input
                type="number"
                min={1}
                value={formData.total_units}
                onChange={(e) => setFormData({ ...formData, total_units: Number(e.target.value) })}
                className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500"
              />
            </FormField>

            <FormField label="Acquisition Cost (ETB)">
              <MoneyInput
                value={formData.acquisition_cost || ''}
                onChange={(val) => setFormData({ ...formData, acquisition_cost: val })}
                placeholder="0.00"
              />
            </FormField>
          </div>

          <FormField label="Property Notes / Land Lease Reference">
            <input
              type="text"
              value={formData.notes || ''}
              onChange={(e) => setFormData({ ...formData, notes: e.target.value })}
              placeholder="e.g. Title Deed No. AA-2023-8871"
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-emerald-500"
            />
          </FormField>

          <div className="flex items-center justify-end gap-3 pt-3 border-t border-gray-100">
            <Button
              type="button"
              variant="outline"
              onClick={() => setIsModalOpen(false)}
            >
              Cancel
            </Button>
            <Button type="submit" variant="primary" isLoading={isSubmitting}>
              Save Property
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
