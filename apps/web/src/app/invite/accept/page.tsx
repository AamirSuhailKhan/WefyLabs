'use client';

import React, { useState, useEffect, Suspense } from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { motion } from 'framer-motion';
import { Mail, Lock, Phone, User, Building, ArrowRight, CheckCircle2, AlertCircle } from 'lucide-react';
import { api } from '@/lib/api-client';
import { WefyLabsLogo } from '@/components/shared/WefyLabsLogo';

function InviteAcceptContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const token = searchParams.get('token') || '';

  const [verifying, setVerifying] = useState(true);
  const [invitationData, setInvitationData] = useState<{
    valid: boolean;
    email: string;
    role: string;
    organization_name: string;
    organization_id: string;
  } | null>(null);
  const [verificationError, setVerificationError] = useState<string | null>(null);

  const [formData, setFormData] = useState({
    name: '',
    password: '',
    phone: '',
  });
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  useEffect(() => {
    if (!token) {
      setVerifying(false);
      setVerificationError('No invitation token provided in URL.');
      return;
    }

    async function verify() {
      try {
        const res = await api.auth.verifyInvitation(token);
        if (res?.data?.valid) {
          setInvitationData(res.data);
          setFormData((prev) => ({
            ...prev,
            name: res.data.email ? res.data.email.split('@')[0].replace('.', ' ').replace(/\b\w/g, l => l.toUpperCase()) : '',
          }));
        } else {
          setVerificationError('Invalid or expired invitation token.');
        }
      } catch (err: any) {
        setVerificationError(err?.message || 'Unable to verify invitation. The link may have expired or been revoked.');
      } finally {
        setVerifying(false);
      }
    }

    verify();
  }, [token]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!formData.password || formData.password.length < 8) {
      setSubmitError('Password must be at least 8 characters.');
      return;
    }

    setSubmitting(true);
    setSubmitError(null);

    try {
      const res = await api.auth.acceptInvitation({
        token,
        name: formData.name || undefined,
        phone: formData.phone || undefined,
        password: formData.password,
      });

      if (res?.data?.success) {
        router.push('/dashboard');
      } else {
        throw new Error(res?.data?.message || 'Failed to accept invitation.');
      }
    } catch (err: any) {
      setSubmitError(err?.message || 'Failed to accept invitation. Please try again.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#F0EDE8] text-[#1A1A1A] flex flex-col items-center justify-center p-4 relative py-12">
      <div className="w-full max-w-[480px] z-10">
        <div className="text-center mb-8">
          <div className="inline-flex justify-center mb-4">
            <WefyLabsLogo className="h-10 w-auto" />
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-[#1A1A1A]">Join Your Team on WefyLabs</h1>
          <p className="text-sm text-[#6B6B6B] mt-1">Autonomous Real Estate Revenue Operating System</p>
        </div>

        <motion.div
          initial={{ opacity: 0, y: 15 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3 }}
          className="bg-white border border-[#E8E4DE] rounded-2xl shadow-xl shadow-black/[0.03] p-8"
        >
          {verifying ? (
            <div className="py-12 flex flex-col items-center space-y-4">
              <div className="animate-spin rounded-full h-8 w-8 border-2 border-[#1A1A1A] border-t-transparent" />
              <p className="text-[13px] font-semibold text-[#6B6B6B] font-mono uppercase tracking-wider">
                Verifying team invitation...
              </p>
            </div>
          ) : verificationError ? (
            <div className="space-y-4 text-center py-6">
              <div className="mx-auto w-12 h-12 rounded-full bg-red-50 flex items-center justify-center text-red-600">
                <AlertCircle className="w-6 h-6" />
              </div>
              <h2 className="text-lg font-bold text-[#1A1A1A]">Invitation Unavailable</h2>
              <p className="text-sm text-[#6B6B6B] max-w-sm mx-auto">{verificationError}</p>
              <div className="pt-4">
                <Link
                  href="/login"
                  className="inline-flex items-center justify-center px-4 py-2 border border-[#E8E4DE] rounded-xl text-sm font-medium text-[#1A1A1A] hover:bg-[#F9F8F6] transition-colors"
                >
                  Return to Sign In
                </Link>
              </div>
            </div>
          ) : invitationData ? (
            <form onSubmit={handleSubmit} className="space-y-5">
              <div className="p-4 rounded-xl bg-[#F9F8F6] border border-[#E8E4DE] space-y-2">
                <div className="flex items-center space-x-2 text-xs font-mono font-semibold uppercase tracking-wider text-[#6B6B6B]">
                  <Building className="w-4 h-4 text-[#1A1A1A]" />
                  <span>Invited Organization</span>
                </div>
                <div className="text-base font-bold text-[#1A1A1A]">{invitationData.organization_name}</div>
                <div className="text-xs text-[#6B6B6B]">
                  Role: <span className="font-semibold uppercase text-[#1A1A1A]">{invitationData.role}</span> &bull; {invitationData.email}
                </div>
              </div>

              {submitError && (
                <div className="p-3 bg-red-50 border border-red-200 rounded-xl text-xs text-red-700 flex items-start space-x-2">
                  <AlertCircle className="w-4 h-4 text-red-600 flex-shrink-0 mt-0.5" />
                  <span>{submitError}</span>
                </div>
              )}

              <div className="space-y-4">
                <div>
                  <label className="block text-xs font-mono uppercase tracking-wider font-semibold text-[#6B6B6B] mb-1.5">
                    Your Full Name
                  </label>
                  <div className="relative">
                    <User className="absolute left-3.5 top-1/2 -translate-y-1/2 w-4 h-4 text-[#A0A0A0]" />
                    <input
                      type="text"
                      required
                      value={formData.name}
                      onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                      placeholder="First Last"
                      className="w-full pl-10 pr-4 py-2.5 bg-white border border-[#E8E4DE] rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-[#1A1A1A] focus:border-transparent transition"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-mono uppercase tracking-wider font-semibold text-[#6B6B6B] mb-1.5">
                    Phone Number
                  </label>
                  <div className="relative">
                    <Phone className="absolute left-3.5 top-1/2 -translate-y-1/2 w-4 h-4 text-[#A0A0A0]" />
                    <input
                      type="tel"
                      value={formData.phone}
                      onChange={(e) => setFormData({ ...formData, phone: e.target.value })}
                      placeholder="+919876543210"
                      className="w-full pl-10 pr-4 py-2.5 bg-white border border-[#E8E4DE] rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-[#1A1A1A] focus:border-transparent transition"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-mono uppercase tracking-wider font-semibold text-[#6B6B6B] mb-1.5">
                    Set Account Password
                  </label>
                  <div className="relative">
                    <Lock className="absolute left-3.5 top-1/2 -translate-y-1/2 w-4 h-4 text-[#A0A0A0]" />
                    <input
                      type="password"
                      required
                      minLength={8}
                      value={formData.password}
                      onChange={(e) => setFormData({ ...formData, password: e.target.value })}
                      placeholder="••••••••"
                      className="w-full pl-10 pr-4 py-2.5 bg-white border border-[#E8E4DE] rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-[#1A1A1A] focus:border-transparent transition"
                    />
                  </div>
                </div>
              </div>

              <button
                type="submit"
                disabled={submitting}
                className="w-full flex items-center justify-center space-x-2 py-3 px-4 bg-[#1A1A1A] hover:bg-[#333333] text-white rounded-xl text-sm font-semibold transition-colors disabled:opacity-50"
              >
                {submitting ? (
                  <span>Joining Team...</span>
                ) : (
                  <>
                    <span>Accept Invitation &amp; Enter Workspace</span>
                    <ArrowRight className="w-4 h-4" />
                  </>
                )}
              </button>
            </form>
          ) : null}
        </motion.div>
      </div>
    </div>
  );
}

export default function InviteAcceptPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen bg-[#F0EDE8] flex items-center justify-center">
          <div className="animate-spin rounded-full h-8 w-8 border-2 border-[#1A1A1A] border-t-transparent" />
        </div>
      }
    >
      <InviteAcceptContent />
    </Suspense>
  );
}

