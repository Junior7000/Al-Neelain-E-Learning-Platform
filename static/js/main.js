// Gesture verification states
const GESTURES = {
    SMILE: 'smile',
    BLINK: 'blink',
    TURN_LEFT: 'turn_left',
    TURN_RIGHT: 'turn_right'
};

let currentGesture = null;
let verificationStep = 0;

function getRandomGesture() {
    const gestures = Object.values(GESTURES);
    return gestures[Math.floor(Math.random() * gestures.length)];
}

function updateGestureInstructions(gesture) {
    const instructionEl = document.getElementById('gesture-instructions');
    if (!instructionEl) return;

    const instructions = {
        [GESTURES.SMILE]: 'Please smile naturally',
        [GESTURES.BLINK]: 'Please blink slowly',
        [GESTURES.TURN_LEFT]: 'Please turn your head slightly left',
        [GESTURES.TURN_RIGHT]: 'Please turn your head slightly right'
    };

    instructionEl.textContent = instructions[gesture] || 'Preparing verification...';
}

async function startGestureVerification() {
    verificationStep = 0;
    currentGesture = getRandomGesture();
    updateGestureInstructions(currentGesture);
    return new Promise(resolve => setTimeout(resolve, 2000)); // Give time to read instructions
}

async function captureAndPost(url, callback, videoEl=null, options={}) {
    let video, stream;
    try {
        // Start with gesture verification if enabled
        if (options.verifyGesture) {
            await startGestureVerification();
        }

        video = videoEl || document.createElement('video');
        stream = await navigator.mediaDevices.getUserMedia({
            video: {
                width: { ideal: 1280 },
                height: { ideal: 720 },
                facingMode: "user"
            }
        });
        
        video.srcObject = stream;
        await video.play();

        // Wait for video to be ready
        await new Promise(resolve => {
            if (video.readyState >= 2) return resolve();
            video.onloadeddata = resolve;
        });

        const canvas = document.createElement('canvas');
        canvas.width = video.videoWidth || 1280;
        canvas.height = video.videoHeight || 720;
        const ctx = canvas.getContext('2d');

        // Add a slight delay for gesture preparation
        await new Promise(resolve => setTimeout(resolve, 1500));

        ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
        const data = canvas.toDataURL('image/jpeg', 0.9);
        
        // Stop the camera
        stream.getTracks().forEach(t => t.stop());

        // Send the image along with gesture verification
        const res = await fetch(url, {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                image: data,
                gesture: options.verifyGesture ? currentGesture : null,
                ...options.extraData
            })
        });

        let json = null;
        try {
            json = await res.json();
            if (json && json.redirect) {
                window.location.href = json.redirect;
                return;
            }
        } catch(e) {
            console.error('Error parsing response:', e);
        }

        callback(json, res.status);

    } catch (err) {
        if (stream) stream.getTracks().forEach(t => t.stop());
        console.error('Camera error:', err);
        alert('Camera error: ' + (err.message || err));
        callback(null, 0);
    }
}

// Enhanced countdown timer
function updateCountdownTimers() {
    const timers = document.querySelectorAll('.countdown-timer');
    timers.forEach(timer => {
        const lectureTime = new Date(timer.dataset.lectureTime);
        const status = timer.dataset.status;
        const now = new Date();
        
        // Convert lecture time to browser's local timezone for comparison
        const localLectureTime = new Date(lectureTime.toLocaleString());
        const diff = localLectureTime - now;

        // Update timer appearance based on status
        timer.classList.remove('ready', 'active', 'future', 'ended');
        timer.classList.add(status);

        let timeText = '';
        if (diff <= 0) {
            if (status === 'ended') {
                timeText = 'Lecture has ended';
            } else if (status === 'active') {
                timeText = 'Lecture in progress';
            } else {
                timeText = 'Starting now!';
            }
        } else {
            // Calculate remaining time
            const days = Math.floor(diff / (1000 * 60 * 60 * 24));
            const hours = Math.floor((diff % (1000 * 60 * 60 * 24)) / (1000 * 60 * 60));
            const minutes = Math.floor((diff % (1000 * 60 * 60)) / (1000 * 60));
            const seconds = Math.floor((diff % (1000 * 60)) / 1000);

            if (days > 0) {
                timeText = `${days}d ${hours}h until start`;
            } else if (hours > 0) {
                timeText = `${hours}h ${minutes}m until start`;
            } else if (minutes > 0) {
                timeText = `${minutes}m ${seconds}s until start`;
            } else {
                timeText = `${seconds}s until start`;
            }
        }

        const countdownText = timer.querySelector('.countdown-text');
        if (countdownText) {
            countdownText.textContent = timeText;
        }
    });
}

// Update countdown every second
setInterval(updateCountdownTimers, 1000);
updateCountdownTimers(); // Initial update

// Assignments and Discussions

// File Upload Preview
function handleFileSelect(event) {
    const file = event.target.files[0];
    const filePreview = document.querySelector('.file-preview');
    
    if (file && filePreview) {
        const fileName = file.name;
        const fileSize = formatFileSize(file.size);
        const fileType = file.type;
        
        let icon = 'bi-file-earmark';
        if (fileType.includes('pdf')) {
            icon = 'bi-file-earmark-pdf';
        } else if (fileType.includes('word')) {
            icon = 'bi-file-earmark-word';
        } else if (fileType.includes('image')) {
            icon = 'bi-file-earmark-image';
        }
        
        filePreview.innerHTML = `
            <div class="alert alert-info">
                <i class="bi ${icon}"></i>
                <div class="alert-content">
                    <div class="alert-title">${fileName}</div>
                    <p class="alert-message">Size: ${fileSize}</p>
                </div>
            </div>
        `;
    }
}

// Format file size
function formatFileSize(bytes) {
    if (bytes === 0) return '0 Bytes';
    const k = 1024;
    const sizes = ['Bytes', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
}

// Initialize file upload listeners
document.querySelectorAll('.file-upload input[type="file"]').forEach(input => {
    input.addEventListener('change', handleFileSelect);
});

// Toggle reply forms in discussions
document.querySelectorAll('.reply-button').forEach(button => {
    button.addEventListener('click', function(e) {
        e.preventDefault();
        const replyFormId = this.getAttribute('data-reply-form');
        const replyForm = document.getElementById(replyFormId);
        if (replyForm) {
            replyForm.style.display = replyForm.style.display === 'none' ? 'block' : 'none';
        }
    });
});

// Form validations
document.querySelectorAll('form').forEach(form => {
    form.addEventListener('submit', function(e) {
        const requiredFields = this.querySelectorAll('[required]');
        let isValid = true;

        requiredFields.forEach(field => {
            if (!field.value.trim()) {
                isValid = false;
                field.classList.add('is-invalid');
            } else {
                field.classList.remove('is-invalid');
            }
        });

        if (!isValid) {
            e.preventDefault();
            alert('Please fill in all required fields');
        }
    });
});

// Assignment due date countdown
function updateDueDateCountdowns() {
    document.querySelectorAll('[data-due-date]').forEach(element => {
        const dueDate = new Date(element.dataset.dueDate);
        const now = new Date();
        const timeLeft = dueDate - now;
        
        if (timeLeft > 0) {
            const days = Math.floor(timeLeft / (1000 * 60 * 60 * 24));
            const hours = Math.floor((timeLeft % (1000 * 60 * 60 * 24)) / (1000 * 60 * 60));
            
            if (days > 0) {
                element.textContent = `${days} days, ${hours} hours left`;
            } else if (hours > 0) {
                element.textContent = `${hours} hours left`;
            } else {
                element.textContent = 'Due soon';
            }
            
            if (timeLeft < (24 * 60 * 60 * 1000)) { // Less than 24 hours
                element.classList.add('due-soon');
            }
        } else {
            element.textContent = 'Overdue';
            element.classList.add('overdue');
        }
    });
}

// Update countdowns every minute
if (document.querySelector('[data-due-date]')) {
    updateDueDateCountdowns();
    setInterval(updateDueDateCountdowns, 60000);
}

// Function to mark attendance with gesture verification
async function markAttendance(lectureId) {
    const statusEl = document.getElementById('attendance-status');
    if (statusEl) statusEl.textContent = 'Starting verification...';

    try {
        await captureAndPost(
            '/attendance/mark',
            (json, status) => {
                if (status === 200 && json && json.status === 'ok') {
                    if (statusEl) {
                        statusEl.textContent = 'Attendance marked successfully!';
                        statusEl.className = 'success-message';
                    }
                    // Refresh the page after 2 seconds to show updated attendance
                    setTimeout(() => window.location.reload(), 2000);
                } else {
                    if (statusEl) {
                        statusEl.textContent = (json && json.message) || 'Verification failed. Please try again.';
                        statusEl.className = 'error-message';
                    }
                }
            },
            null,
            {
                verifyGesture: true,
                extraData: { lecture: lectureId }
            }
        );
    } catch (error) {
        if (statusEl) {
            statusEl.textContent = 'Error: ' + (error.message || 'Unknown error');
            statusEl.className = 'error-message';
        }
    }
}
