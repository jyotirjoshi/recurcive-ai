import { useQuery } from '@tanstack/react-query';
import { brandingApi } from '../services/api';

export function useBranding() {
  const { data: branding, isLoading, error } = useQuery({
    queryKey: ['branding'],
    queryFn: () => brandingApi.get().then(res => res.data),
    staleTime: 5 * 60 * 1000, // 5 minutes
    retry: false
  });

  return { branding, isLoading, error };
}
