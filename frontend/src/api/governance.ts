import { apiClient } from './client';

export type MeetingType = 'REGULAR_BOARD' | 'EXTRAORDINARY_BOARD' | 'ANNUAL_GENERAL_ASSEMBLY';
export type MeetingStatus = 'SCHEDULED' | 'IN_SESSION' | 'ADJOURNED' | 'MINUTES_APPROVED' | 'PUBLISHED';
export type ResolutionCategory =
  | 'POLICY_AMENDMENT'
  | 'BUDGET_APPROVAL'
  | 'SETTLEMENT_AUTHORIZATION'
  | 'CAPITAL_PROJECT'
  | 'UBR_RESOLUTION'
  | 'OFFICER_APPOINTMENT';
export type ResolutionStatus = 'ADOPTED' | 'SUPERSEDED' | 'RESCINDED';

export interface BoardMeeting {
  id: string;
  meeting_number: string;
  meeting_date: string;
  meeting_type: MeetingType;
  location: string;
  total_eligible_members: number;
  members_present_count: number;
  quorum_percentage: string;
  is_quorum_met: boolean;
  agenda: string;
  meeting_minutes: string;
  presided_by: string;
  status: MeetingStatus;
  created_by: string;
  created_at: string;
}

export interface CreateMeetingPayload {
  meeting_number: string;
  meeting_date: string;
  meeting_type: MeetingType;
  location?: string;
  total_eligible_members: number;
  members_present_count: number;
  agenda: string;
  meeting_minutes: string;
  presided_by: string;
}

export interface BoardResolution {
  id: string;
  meeting_id: string;
  resolution_number: string;
  title: string;
  category: ResolutionCategory;
  resolution_text: string;
  votes_in_favor: number;
  votes_against: number;
  votes_abstained: number;
  effective_date: string;
  status: ResolutionStatus;
  signatories?: any[] | null;
  created_by: string;
  created_at: string;
}

export interface CreateResolutionPayload {
  meeting_id: string;
  resolution_number: string;
  title: string;
  category: ResolutionCategory;
  resolution_text: string;
  votes_in_favor: number;
  votes_against?: number;
  votes_abstained?: number;
  effective_date: string;
  signatories?: any[];
}

export const governanceApi = {
  listMeetings: async (meetingType?: MeetingType, status?: MeetingStatus | string): Promise<BoardMeeting[]> => {
    const res = await apiClient.get<BoardMeeting[]>('/governance/meetings', {
      params: { meeting_type: meetingType, status },
    });
    return res.data;
  },

  getMeeting: async (meetingId: string): Promise<BoardMeeting> => {
    const res = await apiClient.get<BoardMeeting>(`/governance/meetings/${meetingId}`);
    return res.data;
  },

  createMeeting: async (payload: CreateMeetingPayload): Promise<BoardMeeting> => {
    const res = await apiClient.post<BoardMeeting>('/governance/meetings', payload);
    return res.data;
  },

  approveMeeting: async (meetingId: string): Promise<BoardMeeting> => {
    const res = await apiClient.post<BoardMeeting>(`/governance/meetings/${meetingId}/approve`);
    return res.data;
  },

  publishMeeting: async (meetingId: string): Promise<BoardMeeting> => {
    const res = await apiClient.post<BoardMeeting>(`/governance/meetings/${meetingId}/publish`);
    return res.data;
  },

  listResolutions: async (category?: ResolutionCategory, status?: ResolutionStatus | string): Promise<BoardResolution[]> => {
    const res = await apiClient.get<BoardResolution[]>('/governance/resolutions', {
      params: { category, status },
    });
    return res.data;
  },

  getResolution: async (resolutionId: string): Promise<BoardResolution> => {
    const res = await apiClient.get<BoardResolution>(`/governance/resolutions/${resolutionId}`);
    return res.data;
  },

  createResolution: async (payload: CreateResolutionPayload): Promise<BoardResolution> => {
    const res = await apiClient.post<BoardResolution>('/governance/resolutions', payload);
    return res.data;
  },

  rescindResolution: async (resolutionId: string, reason: string): Promise<BoardResolution> => {
    const res = await apiClient.post<BoardResolution>(`/governance/resolutions/${resolutionId}/rescind`, null, {
      params: { reason },
    });
    return res.data;
  },
};
