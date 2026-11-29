"""Streamlit UI for optional, isolated, synthetic workflow exercises."""
import streamlit as st
from outreach_validation import _options, note_conflict, classify_contact_notes
from dashboard_data import DEFAULT_DB, referral_detail
from workflow.referral_engine import WorkflowError
from workflow_sandbox import (
    new_token, sandbox_path, create_workspace, reset_workspace, sandbox_time,
    resume_action_step,
    rows, staff, referrals, open_escalations, recent_audit, create_training_referral,
    transition_referral, outreach, change_escalation, recommendation,
    need_categories, documented_needs, record_need, request_priority,
    latest_priority_assessment, confirm_priority,
    approve_assignment, apply_capacity_scenario, integrity,
    escalation_reviewer_scope, reassign_escalation_reviewer,
)


def _actor_options(db):
    return {f"{item['staff_code']} · simulated identity":item['staff_id'] for item in staff(db)}



def _run(action):
    try:
        message = action()
        st.session_state['sandbox_step'] += 1
        st.success(message)
    except (WorkflowError, ValueError, KeyError) as err:
        st.error(f'Workflow rule rejected this request: {err}')
    except Exception as err:
        st.error(f'Demo operation failed: {type(err).__name__}: {err}')


def render_sandbox():
    st.markdown('''<div class="ns-notice">Local synthetic <strong>workflow demonstration</strong>. The staff selection below
    simulates role checks; it is <b>not authentication</b>. Changes are written only to a separately copied
    demonstration database, never to the bundled historical source.</div>''',unsafe_allow_html=True)
    # A Streamlit browser refresh starts a new session. Persist the local
    # demonstration workspace reference in the browser URL so refreshing does
    # not silently switch the user to an empty sandbox. This is a synthetic
    # workspace locator, not a login or access credential.
    saved_token = st.query_params.get('northstar_sandbox')
    try:
        existing_db = sandbox_path(saved_token)
        valid_saved_token = saved_token
    except (TypeError, ValueError):
        existing_db = None
        valid_saved_token = None
    if 'sandbox_token' not in st.session_state:
        st.session_state['sandbox_token'] = valid_saved_token or new_token()
    token = st.session_state['sandbox_token']
    db = sandbox_path(token)
    if st.query_params.get('northstar_sandbox') != token:
        st.query_params['northstar_sandbox'] = token
    if 'sandbox_step' not in st.session_state:
        st.session_state['sandbox_step'] = resume_action_step(db) if db.exists() else 1
    if not db.exists():
        st.info('Create an isolated working copy before performing test actions. The historical dataset stays read-only.')
        if st.button('Create my sandbox database',type='primary'):
            create_workspace(token)
            st.success('Isolated synthetic working copy created.')
            st.rerun()
        return

    a,b,c=st.columns([1.7,1.2,1])
    a.caption('LOCAL WORKSPACE — independent of the historical dashboard')
    b.caption(f"Simulated action timestamp: {sandbox_time(st.session_state['sandbox_step'])}")
    if c.button('Reset sandbox',help='Discard all local test actions and restore a fresh historical copy'):
        reset_workspace(token)
        st.session_state['sandbox_step']=1
        st.session_state.pop('sandbox_ranked',None)
        st.session_state.pop('sandbox_latest_referral',None)
        st.success('Sandbox restored; historical source was not modified.')
        st.rerun()

    st.caption('These actions use caller-selected fictional staff IDs. They illustrate business-rule enforcement only; they are not real user accounts or identity verification.')
    actor_options=_actor_options(db)
    actor_labels=list(actor_options)
    selected_actor=st.selectbox('Simulated staff actor',actor_labels,index=0)
    actor=actor_options[selected_actor]

    tabs=st.tabs(['Referral actions','Outreach','Assignment review','Escalations','Audit history'])
    with tabs[0]:
        st.subheader('Referral status controls')
        if st.button('Create a fictional intake referral',key='create_referral'):
            def create():
                rid,code=create_training_referral(db,actor_id=actor,action_index=st.session_state['sandbox_step'])
                st.session_state['sandbox_latest_referral']=rid
                return f'Created {code} (ID {rid}) with an append-only intake event.'
            _run(create)
        available=referrals(db,limit=110)
        opts=_options(available)
        if opts:
            names=list(opts)
            previous=st.session_state.get('sandbox_latest_referral')
            index=next((i for i,key in enumerate(names) if opts[key]['referral_id']==previous),0)
            chosen=opts[st.selectbox('Referral to update',names,index=index,key='sandbox_case')]
            st.caption(f"Referral code: {chosen['referral_code']} · Internal database ID: {chosen['referral_id']} · Current status: {chosen['current_status']} · Current owner: {chosen['owner_code'] or 'Unassigned'}")
            if chosen['current_status'] in ('Received','Under Review','Awaiting Information'):
                st.markdown('### Document referral needs')
                st.caption('Record at least one fictional client need before reviewing a priority.')
                needs=documented_needs(db,chosen['referral_id'])
                if needs:
                    st.dataframe(needs,hide_index=True,use_container_width=True)
                categories=need_categories(db)
                category_options={row['category_name']:row['category_code'] for row in categories}
                need_category=st.selectbox('Referral need category',list(category_options),
                                            key='need_category')
                need_notes=st.text_input('Description of referral need',
                                         placeholder='Describe the fictional client need',
                                         key='need_notes')
                safety_flag=st.checkbox('Immediate safety concern',key='need_safety',
                                         help='Illustrative safety flag, not clinical triage or an emergency alert.')
                if st.button('Save referral need',key='need_save'):
                    _run(lambda: f"Referral need recorded as #{record_need(db,chosen['referral_id'],actor_id=actor,category_code=category_options[need_category],notes=need_notes,safety_flag=safety_flag,action_index=st.session_state['sandbox_step'])}.")
                st.markdown('### Review and confirm priority')
                st.caption('A recommendation is not a confirmed priority. Review and explicitly confirm it.')
                info_only=st.checkbox('Information-only request',key='priority_information_only')
                if st.button('Generate priority recommendation',key='priority_recommend'):
                    def assess_priority():
                        assessment_id,result=request_priority(
                            db,chosen['referral_id'],actor_id=actor,
                            information_only=info_only,action_index=st.session_state['sandbox_step'])
                        return f"Priority assessment #{assessment_id} recommends {result.priority or 'human review'}."
                    _run(assess_priority)
                assessment=latest_priority_assessment(db,chosen['referral_id'])
                if assessment:
                    st.caption('Recommendation explanation: '+assessment['explanation'])
                    if assessment['confirmed_priority'] is not None:
                        st.success('Confirmed priority: '+assessment['confirmed_priority'])
                    elif assessment['recommended_priority'] is None:
                        st.warning('A priority could not be recommended. Document relevant needs and request a new assessment.')
                    else:
                        possible=['Critical','High','Standard','Routine']
                        recommended=assessment['recommended_priority']
                        confirmed=st.selectbox(
                            'Confirmed priority',possible,index=possible.index(recommended),
                            key=f"confirm_priority_{assessment['assessment_id']}")
                        override=st.text_input(
                            'Reason for changing recommended priority',
                            key=f"priority_override_{assessment['assessment_id']}") if confirmed!=recommended else None
                        if st.button('Confirm priority',key='priority_confirm'):
                            _run(lambda: f"Priority confirmed as {confirmed} (assessment #{confirm_priority(db,assessment['assessment_id'],actor_id=actor,confirmed_priority=confirmed,override_reason=override,action_index=st.session_state['sandbox_step'])}).")
                st.divider()
            states=['Under Review','Awaiting Information','Ready for Assignment','Assigned','In Progress','Closed']
            if chosen['current_status']=='Closed': states=['Under Review']
            next_status=st.selectbox('Requested new status',states,key='sandbox_new_status')
            reason=st.text_input('Reason for status change',value='Demonstration workflow action',key='sandbox_status_reason')
            outcome=None;closure_reason=None
            if next_status=='Closed':
                outcome=st.selectbox('Closure outcome',['NEED_MET','PARTIALLY_MET','NEED_UNMET','DECLINED','UNREACHABLE','DUPLICATE','OUT_OF_SCOPE','ADMIN_OTHER'])
                closure_reason=st.text_input('Documented closure explanation',value='Synthetic test closure',key='sandbox_closure_reason')
            if st.button('Submit status change',type='primary',key='status_submit'):
                _run(lambda: f"Referral {chosen['referral_code']} moved to {transition_referral(db,chosen['referral_id'],actor_id=actor,to_status=next_status,reason=reason,action_index=st.session_state['sandbox_step'],closure_outcome=outcome,closure_reason=closure_reason)}.")
            with st.expander('Current referral event history'):
                events=rows(db,'SELECT changed_at_utc,from_status,to_status,actor_staff_id,reason FROM referral_status_history WHERE referral_id=? ORDER BY status_event_id DESC LIMIT 20',(chosen['referral_id'],))
                st.dataframe(events,hide_index=True,use_container_width=True)
    with tabs[1]:
        st.subheader('Document an outreach attempt')
        available=referrals(db,statuses=['Assigned','In Progress','Awaiting Information'],limit=140)
        available=[r for r in available if r['owner_id'] is not None]
        options=_options(available)
        if not options:
            st.info('No assigned referral currently supports outreach.')
        else:
            rec=options[st.selectbox('Assigned referral',list(options),key='outreach_ref')]
            st.caption(f"Assigned owner: {rec['owner_code']}. Only that staff member can record outreach in the engine.")
            channel=st.selectbox('Contact channel',['Phone','SMS','Email','Portal','In Person','Other'],key='channel')
            result=st.selectbox('Attempt result',['No Answer','Voicemail','Reached','Undeliverable','Declined','Other'],key='attempt_result')
            if result == 'Reached':
                success = True
                st.caption('Successful client contact: Yes (determined by Reached result).')
            elif result in ('No Answer', 'Voicemail', 'Undeliverable'):
                success = False
                st.caption('Successful client contact: No (determined by unsuccessful result).')
            else:
                success = st.checkbox('Successful client conversation occurred',
                                      value=False, key='outreach_success_optional',
                                      help='For Declined or Other, confirm whether an actual conversation occurred.')
            notes=st.text_input('Contact notes',value='Synthetic outreach exercise',key='outreach_note')
            validation = classify_contact_notes(result, notes)
            flagged = note_conflict(result, notes)
            if flagged:
                st.warning('The notes appear inconsistent with the selected contact result. Correct the notes or contact result before recording; acknowledgment cannot override this warning.')
            if validation == 'review':
                st.warning('The notes describe both unsuccessful and successful contact. Confirm the final outcome and document why the selected result is accurate.')
                review_reason=st.text_input('Reason for accepting mixed-contact notes',key='outreach_review_reason')
            else:
                review_reason=None
            reviewed=st.checkbox('I reviewed the notes and confirm they describe the selected contact result.',
                                 value=False,key='outreach_notes_reviewed')
            if st.button('Record outreach attempt',type='primary',key='outreach_submit'):
                if flagged:
                    st.error('Conflicting notes cannot be saved. Correct the narrative or select the accurate attempt result first.')
                elif validation == 'review' and not (review_reason or '').strip():
                    st.error('Document a review reason before saving mixed-contact notes.')
                elif not reviewed:
                    st.error('Review and confirm the outreach notes before submitting.')
                elif not notes.strip():
                    st.error('Enter contact notes before submitting.')
                else:
                    _run(lambda: f"Outreach saved as event #{outreach(db,rec['referral_id'],actor_id=actor,channel=channel,result=result,successful_contact=success,notes=notes.strip(),review_reason=review_reason,action_index=st.session_state['sandbox_step'])}.")
    with tabs[2]:
        st.subheader('Recommendation and supervisor approval')
        st.caption('The baseline dataset is over capacity. Any multiplier applies only to this workspace, not the original dataset. It is a fictional scenario, not a staffing recommendation.')
        mult=st.selectbox('Capacity scenario for working copy',['Baseline (unchanged)','2× fictional capacity','3× fictional capacity','4× fictional capacity'],key='sandbox_mult')
        factor={'Baseline (unchanged)':1,'2× fictional capacity':2,'3× fictional capacity':3,'4× fictional capacity':4}[mult]
        if factor!=1 and st.button('Apply capacity scenario to sandbox',key='mult_apply'):
            _run(lambda:f"Applied {apply_capacity_scenario(db,factor)}× fictional capacity to the isolated working copy.")
        from assignment_preview import preview_choices
        choices=preview_choices(db)
        if not choices:
            st.info('No unassigned, triaged referrals are ready for assignment.')
        else:
            rec_options={f"{r['referral_code']} · {r['current_priority']} · {r['team_name']}":r for r in choices}
            rec=rec_options[st.selectbox('Referral ready for assignment',list(rec_options),key='assign_choice')]
            st.caption(f"Supervisor scope: {rec['supervisor_code']}. Only that supervisor can request and approve assignment in this simulation.")
            if st.button('Generate ranked candidates',key='sandbox_rank'):
                def evaluate():
                    result=recommendation(db,rec['referral_id'],actor,st.session_state['sandbox_step'])
                    st.session_state['sandbox_ranked']={'referral_id':rec['referral_id'], 'actor_id':actor,
                              'candidates':[(c.staff_id,c.staff_code,c.score,c.reasons) for c in result.candidates],
                              'excluded':result.excluded}
                    return f'{len(result.candidates)} eligible candidates. The engine also recorded an auditable recommendation request.'
                _run(evaluate)
            ranked=st.session_state.get('sandbox_ranked')
            if ranked and ranked['referral_id']==rec['referral_id'] and ranked['actor_id']==actor:
                if ranked['candidates']:
                    st.dataframe([{'Coordinator':c[1],'Score':c[2],'Reasons':'; '.join(c[3])} for c in ranked['candidates']],hide_index=True,use_container_width=True)
                    candidates={f'{c[1]} · score {c[2]:.1f}':c[0] for c in ranked['candidates']}
                    selection=st.selectbox('Approve one eligible candidate',list(candidates),key='candidate_for_approval')
                    reason=st.text_input('Assignment approval reason',value='Synthetic supervisor-approved assignment',key='assign_reason')
                    if st.button('Approve assignment in sandbox',type='primary',key='assign_approve'):
                        def approve():
                            sid=approve_assignment(db,rec['referral_id'],actor,candidates[selection],reason=reason,action_index=st.session_state['sandbox_step'])
                            st.session_state.pop('sandbox_ranked',None)
                            return f'Assignment recorded for coordinator #{sid}; source data was not modified.'
                        _run(approve)
                else:
                    st.warning('No eligible coordinator. The assignment engine does not force an allocation.')
                if ranked['excluded']:
                    with st.expander('Excluded coordinators'):
                        st.dataframe(ranked['excluded'],hide_index=True,use_container_width=True)
    with tabs[3]:
        st.subheader('Escalation status transitions')
        items=open_escalations(db)
        opts={f"#{r['escalation_id']} · {r['referral_code']} · {r['escalation_code']} · {r['current_status']}":r for r in items}
        if not opts:
            st.info('No open escalation records remain in this sandbox.')
        else:
            rec=opts[st.selectbox('Escalation',list(opts),key='esc_item')]
            transitions={'Open':'Under Review','Under Review':'Action Taken','Action Taken':'Closed'}
            target=transitions[rec['current_status']]
            st.caption(f"Next permitted status: {target}. Assigned reviewer staff ID: {rec['assigned_reviewer_id'] or 'Not set'}. Related referral status: {rec['referral_status']}.")
            scope=escalation_reviewer_scope(db,rec['escalation_id'],st.session_state['sandbox_step'])
            if not scope['valid']:
                expected=scope['expected_supervisor_id']
                st.warning(f"Reviewer/team mismatch: assigned reviewer #{scope['reviewer_id']} lacks current team scope. "
                           + (f"Referral owner supervisor is staff #{expected}." if expected is not None
                              else 'No current owner-team supervisor could be identified.'))
                if expected is not None:
                    st.caption('To repair this synthetic record, choose the referral team supervisor above and document the reviewer correction first.')
                    correction_reason=st.text_input('Reviewer reassignment reason',
                        value='Correct synthetic reviewer/team mismatch (ESC-VAL-001)',key='reviewer_correction_reason')
                    if st.button(f'Reassign escalation reviewer to staff #{expected}',key='reviewer_reassign'):
                        _run(lambda: f"Escalation reviewer corrected to staff #{reassign_escalation_reviewer(db,rec['escalation_id'],actor_id=actor,new_reviewer_id=expected,reason=correction_reason,action_index=st.session_state['sandbox_step'])}. Referral status unchanged.")
            text=st.text_input('Action taken',value='Documented supervisor review in synthetic sandbox',key='esc_action')
            disposition=st.text_input('Closure disposition (required to close)',value='Supervisor review completed',key='esc_disp') if target=='Closed' else None
            if st.button(f'Move escalation to {target}',type='primary',key='esc_submit'):
                _run(lambda: f"Escalation moved to {change_escalation(db,rec['escalation_id'],actor_id=actor,to_status=target,action=text,action_index=st.session_state['sandbox_step'],disposition=disposition)}. The referral status remains unchanged.")
    with tabs[4]:
        st.subheader('Audit and integrity checks')
        check,fks=integrity(db)
        st.write(f'**SQLite integrity:** {check} · **Foreign-key violations:** {len(fks)}')
        st.dataframe(recent_audit(db),hide_index=True,use_container_width=True)
        st.caption('Only events generated in the sandbox are added here; historical audit events are retained from the source snapshot.')
