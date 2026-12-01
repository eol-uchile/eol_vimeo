require(
    [
        "domReady!",
        "jquery",
        "js/views/video/transcripts/editor"
    ],
    function(doc, $, Editor) {
        var config = JSON.parse(document.getElementById("basic-vimeo-config").textContent);
        var html_id = config.htmlId; // this is block_id hash
        var tabName = config.tabName;
        var eol_video_list = config.eol_video_list;
        var transcripts = new Editor({el: $('#editor-tab-'+html_id).find('.basic_metadata_edit')});
        var storage = TabsEditingDescriptor.getStorage();

        TabsEditingDescriptor.Model.addModelUpdate(
            html_id,
            tabName,
            function () {
                // Advanced, Save
                metadataEditor = storage.MetadataEditor;

                if (metadataEditor) {
                    transcripts.syncAdvancedTab(metadataEditor.collection, metadataEditor);
                }
            }
        );

        TabsEditingDescriptor.Model.addOnSwitch(
            html_id,
            tabName,
            function () {
                // Basic
                metadataEditor = storage.MetadataEditor;

                if (metadataEditor) {
                    transcripts.syncBasicTab(metadataEditor.collection, metadataEditor);
                }
            }
        );

        const editor_container = transcripts.$el;
        const video_url_view = transcripts.settingsView.views.video_url; // este campo es el html5_sources

        function setFieldValue(view, value) {
            view.model.attributes.value = value;
            view.model.attributes.explicitly_set = true;
            view.model.changed.value = value;
            transcripts.handleFieldChanged();
        }
        
        // create html thumbnail start as hide
        thumbnail_editor_html = `
        <li class="field comp-setting-entry metadata_entry is-set" id="eol-update-thumbnail-${html_id}-container" style="display: none;">
            <div class="wrapper-comp-setting">
                <label class="label setting-label">`+gettext("Update thumbnail from Vimeo")+`</label>
                <button id="eol-update-${html_id}" class="action setting-upload update-vimeo" type="button" data-tooltip="`+gettext("Update")+`" value="`+gettext("Update")+`">`+gettext("Update")+`</button>
            </div>
            <span class="tip setting-help">
                <div id="ui-loading-update" class="ui-loading is-hidden">
                    <p>
                        <span class="spin"><span class="icon fa fa-refresh" aria-hidden="true"></span></span>
                        <span class="copy">`+gettext("Updating")+`</span>
                    </p>
                </div>
            </span>
            <span id="eol-update-response" class="tip setting-help"></span>
        </li>
        `
        
        // add thumbnail picture
        editor_container.find('ul.list-input.settings-list').append(thumbnail_editor_html);
        // thumbnail_editor_container is the container of the update thumbnail button
        const thumbnail_editor_container = editor_container.find('#eol-update-thumbnail-' + html_id + '-container');
        // video_url_input is the input field of the video url
        const video_url_input = $('#'+video_url_view.uniqueId);
        // create video select
        editor_container.find('ul.list-input.settings-list').prepend(`
            <li class="field comp-setting-entry metadata_entry">
                <div class="wrapper-comp-setting">
                <label class="label setting-label">`+gettext("Select a video")+`</label>
                    <select id="eol-video-${html_id}">
                        <option value="">`+gettext("External video link")+`</option>
                    </select>
                    <span class="tip setting-help">
                        `+gettext("Select a video previously uploaded to the course or insert an external link in the corresponding field.")+`
                    </span>
                </div>
            </li>
        `);

        // Create video options (the value is only used inside the selector, it is not saved in the block)
        var selected_video_url = null
        var isSelected = false
        eol_video_list.forEach(video => {
            isSelected = video_url_view.model.get('value').includes(video.url_vimeo);  // isSelected is true if the video url is in html5_sources
            if (isSelected){
                selected_video_url = video.url_video;
            }
            $(`#eol-video-${html_id}`).append(
                $('<option>', {
                    value: video.url_vimeo,
                    selected: isSelected
                }).text(video.display_name)
            );
        });
        if (selected_video_url) {
            thumbnail_editor_container.show();
            video_url_input.val(selected_video_url);
            video_url_input.prop('readonly', true);
        }

        // Detect change in video selector
        $('#eol-video-' + html_id).on('change', function(e) {
            const video = eol_video_list.find(function (video) {return video.url_vimeo === e.target.value;});
            const video_url = video ? video.url_vimeo : '';

            // Show or hide the update thumbnail button and lock the video url input when a video is selected
            if (video) {
                video_url_input.prop('readonly', true);
                thumbnail_editor_container.show();
            }
            else{
                video_url_input.prop('readonly', false);
                thumbnail_editor_container.hide();
            }

            // Save the vimeo url in html5_sources (video_url field)
            video_url_input.val(video_url);
            video_url_input.trigger('change');
            setFieldValue(video_url_view, video_url ? [video_url] : []);
        })
        

        // Thumbnail update
        // TODO: move thumbnail update logic to the video upload view

        // extractVimeoIdFromUrl come from eol_vimeo_poster.js
        const utils = window.EolVimeoUtils;

        // Show the update thumbnail button if the current video is from Vimeo
        const current_url = video_url_view.model.get('value')[0];
        if (current_url && utils.extractVimeoIdFromUrl(current_url)) {
            thumbnail_editor_container.show();
        }

        function updateVimeoThumb(vimeo_id) {
            if (!vimeo_id) {return Promise.resolve('');}
            const options = {
                method: 'GET',
                credentials: 'same-origin',
                headers: { 'Accept': 'application/json' }
            };
            return fetch('/eolvimeo/update_thumbnail/' + encodeURIComponent(vimeo_id), options)
                .then(function (response) { return response.ok ? response.json() : {}; })
                .then(function (data) { return data.result === 'success'; })
                .catch(function () { return ''; });
        }
        
        // Add update thumbnail function: forces the refresh from Vimeo and saves it in EolVimeoVideo
        $('#eol-update-' + html_id).bind('click', function(e) {
            const vimeo_id = utils.extractVimeoIdFromUrl(video_url_view.model.get('value').at(0));
            $('#ui-loading-update').show();
            $('#eol-update-response').text('');
            updateVimeoThumb(vimeo_id).then(function (success) {
                if (success) {
                    $('#eol-update-response').text(gettext("Update thumbnail from Vimeo"));
                }
                else {
                    $('#eol-update-response').text(gettext("There was an error updating the thumbnail."));
                }
                $('#ui-loading-update').hide();
            });
        });
    }
);
