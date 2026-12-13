/**
 * The edit-before-approving editor (B3), shared by the chat approval card and
 * the Inbox request screen. Drawn from `argumentsEdit.ts` (the web's pure
 * field logic, mirrored); the server re-checks every edit against the paused
 * call, so a stale or forged copy here is refused there, never run.
 */
import { useState } from 'react';
import { Pressable, StyleSheet, TextInput, View } from 'react-native';

import { Button } from '../../components/Button';
import { ErrorText } from '../../components/ErrorText';
import { Text } from '../../components/Text';
import { fontFamily } from '../../fonts';
import { spacing, typography, useTheme } from '../../theme';
import { fromFields, setField, toFields, type ArgumentField } from './argumentsEdit';

export function ArgumentEditor({
  args,
  submitLabel = 'Approve with edits',
  busy = false,
  onSubmit,
  onCancel,
}: {
  args: Record<string, unknown>;
  submitLabel?: string;
  busy?: boolean;
  onSubmit: (edited: Record<string, unknown>) => void;
  onCancel: () => void;
}) {
  const { colors, spacing: s, radius: r } = useTheme();
  const [fields, setFields] = useState<ArgumentField[]>(() => toFields(args));
  const [errors, setErrors] = useState<Record<string, string>>({});

  const submit = () => {
    const parsed = fromFields(fields);
    if (!parsed.ok) {
      setErrors(parsed.errors);
      return;
    }
    setErrors({});
    onSubmit(parsed.args);
  };

  return (
    <View style={{ gap: s.sm }}>
      <Text style={[typography.caption, { color: colors.mutedText }]}>
        Edit, then approve. The edited call is checked again before it runs.
      </Text>
      {fields.map((field) => (
        <View key={field.key} style={{ gap: 2 }}>
          <Text style={[typography.caption, { color: colors.mutedText }]}>{field.key}</Text>
          {field.kind === 'boolean' ? (
            <Pressable
              accessibilityRole="switch"
              accessibilityState={{ checked: Boolean(field.value) }}
              accessibilityLabel={field.key}
              disabled={busy}
              onPress={() => setFields((prev) => setField(prev, field.key, !field.value))}
              style={({ pressed }) => [
                styles.toggle,
                {
                  borderColor: colors.border,
                  borderRadius: r.md,
                  backgroundColor: colors.surface,
                  opacity: pressed ? 0.7 : 1,
                },
              ]}
            >
              <Text style={[typography.body, { color: colors.text }]}>
                {field.value ? 'Yes' : 'No'}
              </Text>
            </Pressable>
          ) : (
            <TextInput
              value={String(field.value)}
              onChangeText={(text) => {
                setFields((prev) => setField(prev, field.key, text));
                setErrors((prev) => ({ ...prev, [field.key]: '' }));
              }}
              editable={!busy}
              multiline={field.kind === 'longtext' || field.kind === 'json'}
              keyboardType={field.kind === 'number' ? 'decimal-pad' : 'default'}
              accessibilityLabel={field.key}
              placeholderTextColor={colors.mutedText}
              style={[
                styles.input,
                {
                  color: colors.text,
                  backgroundColor: colors.inputBackground,
                  borderColor: errors[field.key] ? colors.danger : colors.border,
                  borderRadius: r.md,
                  fontFamily: fontFamily.regular,
                  minHeight: field.kind === 'longtext' || field.kind === 'json' ? 76 : 44,
                  textAlignVertical: field.kind === 'longtext' || field.kind === 'json' ? 'top' : 'center',
                },
              ]}
            />
          )}
          <ErrorText message={errors[field.key] || null} />
        </View>
      ))}
      <View style={{ flexDirection: 'row', gap: s.sm }}>
        <View style={{ flex: 1 }}>
          <Button title={submitLabel} onPress={submit} loading={busy} />
        </View>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Cancel editing"
          onPress={onCancel}
          style={styles.textAction}
        >
          <Text style={[typography.label, { color: colors.mutedText }]}>Cancel</Text>
        </Pressable>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  input: { borderWidth: StyleSheet.hairlineWidth, paddingHorizontal: 12, paddingVertical: 10, fontSize: 14 },
  toggle: { borderWidth: StyleSheet.hairlineWidth, minHeight: 44, paddingHorizontal: 12, justifyContent: 'center' },
  textAction: { minHeight: 44, paddingHorizontal: spacing.md, justifyContent: 'center' },
});
