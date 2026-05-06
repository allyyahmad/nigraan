/**
 * HistoryScreen — recent guard assignments.
 */

import React from 'react';
import {
  ScrollView,
  StyleSheet,
  Text,
  View,
  RefreshControl,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useGetMyIncidentsQuery } from '../../lib/api';
import { IncidentCard } from '../../components/IncidentCard';

export default function HistoryScreen() {
  const {
    data: incidents = [],
    isLoading,
    isFetching,
    refetch,
  } = useGetMyIncidentsQuery();

  const sorted = [...incidents].sort(
    (a, b) =>
      new Date(b.detection_time).getTime() -
      new Date(a.detection_time).getTime(),
  );

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <ScrollView
        style={styles.scroll}
        contentContainerStyle={styles.content}
        refreshControl={
          <RefreshControl
            refreshing={isFetching}
            onRefresh={refetch}
            tintColor="#DC2626"
            colors={['#DC2626']}
          />
        }
      >
        <Text style={styles.kicker}>ASSIGNMENT LOG</Text>
        <Text style={styles.title}>History</Text>
        <Text style={styles.subtitle}>
          Last dispatched incidents assigned to this guard.
        </Text>

        <View style={styles.list}>
          {isLoading ? (
            <Text style={styles.empty}>Loading history...</Text>
          ) : sorted.length === 0 ? (
            <Text style={styles.empty}>No guard assignments found.</Text>
          ) : (
            sorted.map((incident) => (
              <IncidentCard
                key={incident.incident_id}
                incident={incident}
              />
            ))
          )}
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: {
    flex: 1,
    backgroundColor: '#0A0A0F',
  },
  scroll: {
    flex: 1,
  },
  content: {
    padding: 16,
    paddingBottom: 32,
  },
  kicker: {
    color: '#DC2626',
    fontSize: 12,
    fontWeight: '800',
    letterSpacing: 1.4,
    marginTop: 8,
    marginBottom: 8,
  },
  title: {
    color: '#F9FAFB',
    fontSize: 30,
    fontWeight: '900',
    letterSpacing: 0,
  },
  subtitle: {
    color: '#9CA3AF',
    fontSize: 14,
    lineHeight: 20,
    marginTop: 6,
  },
  list: {
    marginTop: 22,
  },
  empty: {
    color: '#6B7280',
    textAlign: 'center',
    marginTop: 32,
    fontSize: 14,
  },
});
